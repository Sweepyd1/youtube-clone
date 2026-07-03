from fastapi import APIRouter

router = APIRouter(prefix="/video-actions", tags=["Действия с видео"])


@router.post("/like")
async def new_comment():
    pass


@router.delete("/dislike")
async def delete_comment():
    pass


@router.post("/later")
async def edit_comment():
    pass
