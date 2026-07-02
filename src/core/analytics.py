import datetime
import clickhouse_connect
from typing import List, Dict, Any
import logging

logger = logging.getLogger(__name__)

class ClickHouseClient:
    def __init__(self, host: str, port: int, user: str, password: str):
        self.client = clickhouse_connect.get_client(
            host=host,
            port=port,
            username=user,
            password=password
        )
        
    def create_database_and_table(self, database: str):
        """Создает базу данных и таблицу для логов"""
        try:
            
            self.client.command(f"CREATE DATABASE IF NOT EXISTS {database}")
            logger.info(f"Database {database} verified")
            
            query = f"""
            CREATE TABLE IF NOT EXISTS {database}.request_logs (
                request_id String,
                method String,
                path String,
                query_params String,
                status_code UInt16,
                elapsed_time Float64,
                client_ip String,
                user_agent String,
                timestamp DateTime
            ) ENGINE = MergeTree()
            ORDER BY (timestamp, request_id)
            """
            self.client.command(query)
            logger.info(f"Table {database}.request_logs created/verified")
        except Exception as e:
            logger.error(f"Error setting up ClickHouse: {e}")
            raise
            
    def insert_batch(self, database: str, logs: List[Dict[str, Any]]):
        """Вставляет батч логов в ClickHouse"""
        if not logs:
            return
            
        columns = [
            'request_id', 'method', 'path', 'query_params', 
            'status_code', 'elapsed_time', 'client_ip', 'user_agent', 'timestamp'
        ]
        
        data = []
        for log in logs:
            ts = log.get('timestamp')
            
            if isinstance(ts, (int, float)):
                ts = datetime.datetime.utcfromtimestamp(ts)
            elif isinstance(ts, str):
                try:
                    ts = datetime.datetime.fromisoformat(ts)
                except:
                    ts = datetime.datetime.utcnow()
            
            row = (
                log.get('request_id', ''),
                log.get('method', ''),
                log.get('path', ''),
                str(log.get('query_params', {})),
                log.get('status_code', 0),
                log.get('elapsed_time', 0.0),
                log.get('client_ip', ''),
                log.get('user_agent', ''),
                ts 
            )
            data.append(row)
        
        self.client.insert(
            f'{database}.request_logs',
            data,
            column_names=columns
        )
        logger.info(f"Inserted {len(data)} logs to ClickHouse")
        
    def close(self):
        self.client.close()

import asyncio
import json
import logging
from typing import List, Dict, Any
import aio_pika
from aio_pika import Message
from datetime import datetime

from config import settings
from clickhouse_client import ClickHouseClient

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class AnalyticsWorker:
    def __init__(self):
        self.clickhouse = ClickHouseClient(
            host=settings.CLICKHOUSE_HOST,
            port=settings.CLICKHOUSE_PORT,
            user=settings.CLICKHOUSE_USER,
            password=settings.CLICKHOUSE_PASSWORD
        )
        self.batch: List[Dict[str, Any]] = []
        self.last_flush_time = asyncio.get_event_loop().time()
        
    async def initialize(self):
        """Инициализация сервиса"""
        self.clickhouse.create_database_and_table(settings.CLICKHOUSE_DATABASE)
        logger.info("Analytics service initialized")
        
    async def flush_batch(self):
        """Отправляет накопленные логи в ClickHouse"""
        if self.batch:
            try:
                self.clickhouse.insert_batch(settings.CLICKHOUSE_DATABASE, self.batch)
                self.batch.clear()
                self.last_flush_time = asyncio.get_event_loop().time()
            except Exception as e:
                logger.error(f"Failed to flush batch to ClickHouse: {e}")
                
    async def process_message(self, message: aio_pika.IncomingMessage):
        """Обрабатывает одно сообщение из очереди"""
        async with message.process():
            try:
                log_data = json.loads(message.body.decode('utf-8'))
                
                self.batch.append(log_data)
                
                if len(self.batch) >= settings.BATCH_SIZE:
                    await self.flush_batch()
                    
            except json.JSONDecodeError as e:
                logger.error(f"Failed to decode message: {e}")
            except Exception as e:
                logger.error(f"Error processing message: {e}")
                
    async def batch_timeout_checker(self):
        """Проверяет таймаут батча и отправляет его если нужно"""
        while True:
            await asyncio.sleep(1)  
            current_time = asyncio.get_event_loop().time()
            
            if self.batch and (current_time - self.last_flush_time) >= settings.BATCH_TIMEOUT:
                await self.flush_batch()
                
    async def run(self):
        """Основной цикл работы воркера"""
        await self.initialize()
        

        connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
        async with connection:
            channel = await connection.channel()
            
 
            queue = await channel.declare_queue(
                settings.QUEUE_NAME,
                durable=True
            )
            
            timeout_task = asyncio.create_task(self.batch_timeout_checker())
            
            logger.info(f"Started consuming from queue: {settings.QUEUE_NAME}")
            
            await queue.consume(self.process_message)
            
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
 
                await self.flush_batch()
                timeout_task.cancel()
                
    def shutdown(self):
        """Корректное завершение работы"""
        self.clickhouse.close()

async def main():
    worker = AnalyticsWorker()
    try:
        await worker.run()
    except KeyboardInterrupt:
        logger.info("Shutting down analytics service...")
    finally:
        worker.shutdown()

if __name__ == "__main__":
    asyncio.run(main())