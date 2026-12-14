from typing import Sequence

from fastapi import APIRouter, status, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import get_current_buyer, get_current_admin
from app.db_depends import get_async_db
from app.models.reviews import ReviewsModel
from app.models.users import User as UserModel
from app.models.products import Product as ProductModel
from app.schemas.review import ReviewSchema, ReviewCreate
from app.services.services import get_review_find, update_product_rating

router = APIRouter(
    prefix="/reviews",
    tags=["reviews"],
)


@router.get("/", response_model=list[ReviewSchema], status_code=status.HTTP_200_OK)
async def get_all_reviews(db: AsyncSession = Depends(get_async_db)) -> list[ReviewSchema]:
    """
    Возвращает список всех товаров.
    """
    reviews = (await db.scalars(
        select(ReviewsModel)
        .where(ReviewsModel.is_active == True)
    )).all()

    return reviews


@router.get("/{review_id}", response_model=ReviewSchema, status_code=status.HTTP_200_OK)
async def get_review(review_id: int, db: AsyncSession = Depends(get_async_db)) -> ReviewSchema:
    """
    Возвращает детальную информацию об отзыве по его ID.
    """
    db_review = await get_review_find(review_id, db)

    return db_review


@router.post("/", response_model=ReviewSchema, status_code=status.HTTP_201_CREATED)
async def create_review(
    review: ReviewCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_buyer)
):
    """
    Создаёт новый отзыв, привязанный к текущему покупателю (только для 'buyer').
    """
    db_review = ReviewsModel(**review.model_dump(), user_id=current_user.id)
    db.add(db_review)
    await db.commit()
    await db.refresh(db_review)

    await update_product_rating(db_review.id, db)

    return db_review


@router.put("/{review_id}", response_model=ReviewSchema)
async def update_review(
    review_id: int,
    review: ReviewCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_buyer),
    admin: UserModel = Depends(get_current_admin)
):
    """
    Обновляет отзыв, если он принадлежит текущему покупателю (только для 'buyer').
    """
    result = await db.scalars(select(ReviewsModel).
                              where(
        ReviewsModel.id == review_id,
        ReviewsModel.is_active == True)
    )
    db_review = result.first()

    if not db_review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found"
        )

    if db_review.user_id != current_user.id or db_review.user_id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own review or admin"
        )

    await db.execute(
        update(ReviewsModel).where(ProductModel.id == review_id).values(**review.model_dump())
    )
    await db.commit()
    await db.refresh(db_review)  # Для консистентности данных

    await update_product_rating(review_id, db)

    return db_review


router.delete("/{review_id}", response_model=ReviewSchema)
async def delete_review(
    review_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_buyer),
    admin: UserModel = Depends(get_current_admin)
):
    """
    Выполняет мягкое удаление отзыва, если он принадлежит текущему покупателю (только для 'buyer' или 'admin').
    """
    result = await db.scalars(
        select(ReviewsModel).
        where(
            ReviewsModel.id == review_id,
            ReviewsModel.is_active == True
        )
    )
    review = result.first()

    if not review:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found or inactive"
        )

    if review.user_id != current_user.id or review.user_id != admin.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own reviews or admin"
        )

    await db.execute(
        update(ReviewsModel).
        where(ReviewsModel.id == review_id).
        values(is_active=False)
    )
    await db.commit()
    await db.refresh(review)  # Для возврата is_active = False

    await update_product_rating(review_id, db)

    return review
