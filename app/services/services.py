import jwt
from fastapi import HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update

from app.auth import oauth2_scheme
from app.db_depends import get_async_db
from app.models.reviews import ReviewsModel
from app.schemas import Product as ProductSchema, RefreshTokenRequest, ReviewSchema
from app.config import SECRET_KEY, ALGORITHM
from app.models.users import User as UserModel
from app.models.products import Product as ProductModel
from app.models.categories import Category as CategoryModel


async def for_tokens(body: RefreshTokenRequest, db: AsyncSession) -> UserModel:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    refresh_token = body.refresh_token

    try:
        payload = jwt.decode(refresh_token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str | None = payload.get("sub")
        token_type: str | None = payload.get("token_type")

        # Проверяем, что токен действительно refresh
        if email is None or token_type != "refresh":
            raise credentials_exception

    except jwt.ExpiredSignatureError:
        # refresh-токен истёк
        raise credentials_exception
    except jwt.PyJWTError:
        # подпись неверна или токен повреждён
        raise credentials_exception

    # Проверяем, что пользователь существует и активен
    result = await db.scalars(
        select(UserModel).where(
            UserModel.email == email,
            UserModel.is_active == True
        )
    )
    user = result.first()
    if user is None:
        raise credentials_exception

    return user


# def get_product(product_id: int, db: Session = Depends(get_db)) -> ProductSchema:
# async def get_product_find(product_id: int, db: AsyncSession = Depends(get_async_db)) -> ProductSchema:
async def get_product_find(product_id: int, db: AsyncSession) -> ProductSchema:
    """
    Проверка существования товара
    :param product_id:
    :param db:
    :return: Выборка по товару db_product
    """
    # db_product = db.scalars(select(ProductModel)
    #                         .where(ProductModel.is_active == True,
    #                                ProductModel.id == product_id)
    #                         ).first()

    db_product = (await db.scalars(select(ProductModel)
                            .where(ProductModel.is_active == True,
                                   ProductModel.id == product_id)
                            )).first()
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    return db_product


# async def get_category(category_id: int, db: AsyncSession = Depends(get_async_db)) -> None:
async def get_category(category_id: int, db: AsyncSession):
    """
    Проверка существования категории
    :param category_id:
    :param db:
    :return: None
    """

    # category = db.scalars(select(CategoryModel)
    #                       .where(CategoryModel.is_active == True,
    #                              CategoryModel.id == category_id)
    #                       ).first()

    category = (await db.scalars(select(CategoryModel)
                          .where(CategoryModel.is_active == True,
                                 CategoryModel.id == category_id)
                          )).first()
    if category is None:
        raise HTTPException(status_code=400, detail="Parent category not found")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_async_db),
):
    """
    Проверяет JWT и возвращает текущего пользователя из базы данных.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
        )

        email: str | None = payload.get("sub")
        token_type: str | None = payload.get("token_type")  # New
        if email is None or token_type != "access":  # New
            raise credentials_exception

    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        )

    except jwt.PyJWTError:
        raise credentials_exception

    result = await db.scalars(
        select(UserModel).where(
            UserModel.email == email,
            UserModel.is_active == True,
        )
    )

    user = result.first()

    if user is None:
        raise credentials_exception

    return user


async def get_review_find(review_id: int, db: AsyncSession) -> ReviewSchema:
    """
    Проверка существования товара
    :param review_id:
    :param db:
    :return: Выборка по отзыву db_review
    """
    db_review = (await db.scalars(select(ReviewsModel)
                            .where(ReviewsModel.is_active == True,
                                   ReviewsModel.id == review_id)
                            )).first()
    if db_review is None:
        raise HTTPException(status_code=404, detail="Review not found")

    return db_review


async def update_product_rating(product_id: int, db: AsyncSession):
    result = await db.execute(select(func.avg(ReviewsModel.grade)).
                              where(ProductModel.id == product_id,
                                    ProductModel.is_active == True
                                    )
                              )

    avg_product_rating = result.scalars()

    await (db.execute(update(ProductModel)
                      .where(ProductModel.id == product_id,
                           ProductModel.is_active == True)
                      .values(rating=float(avg_product_rating or 0))
                      )
           )
    await db.commit()

