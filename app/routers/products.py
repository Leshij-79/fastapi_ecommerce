from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
# from sqlalchemy.orm import Session

from app.models.products import Product as ProductModel
from app.models.categories import Category as CategoryModel
from app.models.users import User as UserModel
from app.schemas import Product as ProductSchema, ProductCreate
from app.db_depends import get_async_db
from app.auth import get_current_seller
# from app.db_depends import get_db

# Создаём маршрутизатор для товаров
router = APIRouter(
    prefix="/products",
    tags=["products"],
)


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


@router.get("/", response_model=list[ProductSchema], status_code=status.HTTP_200_OK)
async def get_all_products(db: AsyncSession = Depends(get_async_db)) -> Sequence[ProductSchema]:
    """
    Возвращает список всех товаров.
    """
    # products = db.scalars(
    #     select(ProductModel)
    #     .where(ProductModel.is_active == True)
    # ).all()

    products = (await db.scalars(
        select(ProductModel)
        .where(ProductModel.is_active == True)
    )).all()
    return products


# @router.post("/", response_model=ProductSchema, status_code=status.HTTP_201_CREATED)
# async def create_product(product: ProductCreate, db: AsyncSession = Depends(get_async_db)) -> ProductSchema:
#     """
#     Создаёт новый товар.
#     """
#     # Проверка существования категории
#     await get_category(product.category_id, db)
#
#     # Создание нового товара
#     db_product = ProductModel(**product.model_dump())
#     db.add(db_product)
#     # db.commit()
#     await db.commit()
#     # db.refresh(db_product)
#     await db.refresh(db_product)
#
#     return db_product


@router.get("/category/{category_id}", response_model=list[ProductSchema], status_code=status.HTTP_200_OK)
async def get_products_by_category(category_id: int, db: AsyncSession = Depends(get_async_db) ) -> Sequence[ProductSchema]:
    """
    Возвращает список товаров в указанной категории по её ID.
    """
    await get_category(category_id, db)

    # products = db.scalars(
    #     select(ProductModel)
    #     .where(ProductModel.is_active == True,
    #            ProductModel.category_id == category_id)
    # ).all()

    products = (await db.scalars(
        select(ProductModel)
        .where(ProductModel.is_active == True,
               ProductModel.category_id == category_id)
    )).all()
    return products


@router.get("/{product_id}", response_model=ProductSchema, status_code=status.HTTP_200_OK)
async def get_product(product_id: int, db: AsyncSession = Depends(get_async_db)) -> ProductSchema:
    """
    Возвращает детальную информацию о товаре по его ID.
    """
    # db_product = get_product(product_id, db)

    db_product = await get_product_find(product_id, db)

    return db_product


# @router.put("/{product_id}", response_model=ProductSchema, status_code=status.HTTP_200_OK)
# async def update_product(product_id: int, product: ProductCreate, db: AsyncSession = Depends(get_async_db)) -> ProductSchema:
#     """
#     Обновляет товар по его ID.
#     """
#     # Проверка существования товара
#     # db_product = get_product(product_id, db)
#     db_product = await get_product_find(product_id, db)
#
#     # Проверка существования категории
#     # get_category(product.category_id, db)
#     await get_category(product.category_id, db)
#
#     # Обновление товара
#     await db.execute(
#         update(ProductModel)
#         .where(ProductModel.id == product_id)
#         .values(**product.model_dump())
#     )
#     # db.commit()
#     await db.commit()
#     # db.refresh(db_product)
#     await db.refresh(db_product)
#
#     return db_product


# @router.delete("/{product_id}", status_code=status.HTTP_200_OK)
# async def delete_product(product_id: int, db: AsyncSession = Depends(get_async_db)) -> dict:
#     """
#     Удаляет товар по его ID.
#     """
#     # Проверка существования товара
#     product = await get_product_find(product_id, db)
#
#     # Удаление товара из активных
#     # db.execute(update(ProductModel)
#     #            .where(ProductModel.id == product_id)
#     #            .values(is_active=False)
#     # )
#     product.is_active = False
#     # db.commit()
#     await db.commit()
#     return {"status": "success", "message": "Product marked as inactive"}


# Добавление проверки прав пользователя


@router.post("/", response_model=ProductSchema, status_code=status.HTTP_201_CREATED)
async def create_product(
    product: ProductCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_seller)
):
    """
    Создаёт новый товар, привязанный к текущему продавцу (только для 'seller').
    """
    # category_result = await db.scalars(
    #     select(CategoryModel).where(CategoryModel.id == product.category_id, CategoryModel.is_active == True)
    # )
    # if not category_result.first():
    #     raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")
    await get_category(product.category_id, db)

    db_product = ProductModel(**product.model_dump(), seller_id=current_user.id)
    db.add(db_product)
    await db.commit()
    await db.refresh(db_product)  # Для получения id и is_active из базы
    return db_product


@router.put("/{product_id}", response_model=ProductSchema)
async def update_product(
    product_id: int,
    product: ProductCreate,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_seller)
):
    """
    Обновляет товар, если он принадлежит текущему продавцу (только для 'seller').
    """
    result = await db.scalars(select(ProductModel).where(ProductModel.id == product_id, ProductModel.is_active == True))
    db_product = result.first()
    if not db_product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if db_product.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only update your own products")
    category_result = await db.scalars(
        select(CategoryModel).where(CategoryModel.id == product.category_id, CategoryModel.is_active == True)
    )
    if not category_result.first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")
    await db.execute(
        update(ProductModel).where(ProductModel.id == product_id).values(**product.model_dump())
    )
    await db.commit()
    await db.refresh(db_product)  # Для консистентности данных
    return db_product


@router.delete("/{product_id}", response_model=ProductSchema)
async def delete_product(
    product_id: int,
    db: AsyncSession = Depends(get_async_db),
    current_user: UserModel = Depends(get_current_seller)
):
    """
    Выполняет мягкое удаление товара, если он принадлежит текущему продавцу (только для 'seller').
    """
    result = await db.scalars(
        select(ProductModel).where(ProductModel.id == product_id, ProductModel.is_active == True)
    )
    product = result.first()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found or inactive")
    if product.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only delete your own products")
    await db.execute(
        update(ProductModel).where(ProductModel.id == product_id).values(is_active=False)
    )
    await db.commit()
    await db.refresh(product)  # Для возврата is_active = False
    return product
