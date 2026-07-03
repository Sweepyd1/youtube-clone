from fastapi import APIRouter

router = APIRouter(prefix="/comments", tags=["Комментарии"])


@router.post("/create")
async def new_comment():
    pass


@router.delete("/delete")
async def delete_comment():
    pass


@router.post("/edit")
async def edit_comment():
    pass
