from enum import Enum
from typing import Sequence

from fastapi import APIRouter, Depends, HTTPException, status, Query, UploadFile, File, Form
from sqlalchemy import select, update, func, desc
from sqlalchemy.ext.asyncio import AsyncSession
# from sqlalchemy.orm import Session

from app.models.products import Product as ProductModel
from app.models.categories import Category as CategoryModel
from app.models.users import User as UserModel
from app.schemas.product import Product as ProductSchema, ProductCreate, ProductList
from app.db_depends import get_async_db
from app.auth import get_current_seller
from app.services.services import get_product_find, get_category
# from app.db_depends import get_db

# для медиа
from pathlib import Path
import uuid


# Настройки медиа

BASE_DIR = Path(__file__).resolve().parent.parent.parent
MEDIA_ROOT = BASE_DIR / "media" / "products"
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2 097 152 байт

# Создаём маршрутизатор для товаров
router = APIRouter(
    prefix="/products",
    tags=["products"],
)


# @router.get("/", response_model=list[ProductSchema], status_code=status.HTTP_200_OK)
# async def get_all_products(db: AsyncSession = Depends(get_async_db)) -> Sequence[ProductSchema]:
#     """
#     Возвращает список всех товаров.
#     """
#     # products = db.scalars(
#     #     select(ProductModel)
#     #     .where(ProductModel.is_active == True)
#     # ).all()
#
#     products = (await db.scalars(
#         select(ProductModel)
#         .where(ProductModel.is_active == True)
#     )).all()
#     return products

async def save_product_image(file: UploadFile) -> str:
    """
    Сохраняет изображение товара и возвращает относительный URL.
    """
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Only JPG, PNG or WebP images are allowed")

    content = await file.read()
    if len(content) > MAX_IMAGE_SIZE:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Image is too large")

    extension = Path(file.filename or "").suffix.lower() or ".jpg"
    file_name = f"{uuid.uuid4()}{extension}"
    file_path = MEDIA_ROOT / file_name
    file_path.write_bytes(content)

    return f"/media/products/{file_name}"

def remove_product_image(url: str | None) -> None:
    """
    Удаляет файл изображения, если он существует.
    """
    if not url:
        return
    relative_path = url.lstrip("/")
    file_path = BASE_DIR / relative_path
    if file_path.exists():
        file_path.unlink()


class ProductSortField(str, Enum):  # new
    id = "id"
    created_at = "created_at"


class SortDir(str, Enum):  # new
    asc = "asc"
    desc = "desc"


@router.get("/", response_model=ProductList)
async def get_all_products(
        page: int = Query(1, ge=1),
        page_size: int = Query(20, ge=1, le=100),
        category_id: int | None = Query(
            None, description="ID категории для фильтрации"),
        search: str | None = Query(
            None, min_length=1, description="Поиск по названию товара"),
        min_price: float | None = Query(
            None, ge=0, description="Минимальная цена товара"),
        max_price: float | None = Query(
            None, ge=0, description="Максимальная цена товара"),
        in_stock: bool | None = Query(
            None, description="true — только товары в наличии, false — только без остатка"),
        seller_id: int | None = Query(
            None, description="ID продавца для фильтрации"),
        sort_by: ProductSortField = Query(
            ProductSortField.id, description="Поле сортировки"),
        sort_dir: SortDir = Query(
            SortDir.asc, description="Направление сортировки"),
        db: AsyncSession = Depends(get_async_db),
):
    """
    Возвращает список всех активных товаров с поддержкой фильтров.
    """
    # Проверка логики min_price <= max_price
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="min_price не может быть больше max_price",
        )

    # Формируем список фильтров
    filters = [ProductModel.is_active == True]

    if category_id is not None:
        filters.append(ProductModel.category_id == category_id)
    if min_price is not None:
        filters.append(ProductModel.price >= min_price)
    if max_price is not None:
        filters.append(ProductModel.price <= max_price)
    if in_stock is not None:
        filters.append(ProductModel.stock > 0 if in_stock else ProductModel.stock == 0)
    if seller_id is not None:
        filters.append(ProductModel.seller_id == seller_id)

    SORT_MAPPING = {
        ProductSortField.id: ProductModel.id,
        ProductSortField.created_at: ProductModel.created_at,
    }
    sort_by_mapping = SORT_MAPPING[sort_by]
    sort_conditions = sort_by_mapping.asc() if sort_dir == SortDir.asc else sort_by_mapping.desc()

    # Подсчёт общего количества с учётом фильтров
    total_stmt = select(func.count()).select_from(ProductModel).where(*filters)

    rank_col = None
    if search is not None:
        search_value = search.strip()
        if search_value:
            # filters.append(func.lower(ProductModel.name).like(f"%{search_value.lower()}%"))
            ts_query = func.websearch_to_tsquery('english', search_value)
            filters.append(ProductModel.tsv.op('@@')(ts_query))
            rank_col = func.ts_rank_cd(ProductModel.tsv, ts_query).label("rank")
            # total с учётом полнотекстового фильтра
            total_stmt = select(func.count()).select_from(ProductModel).where(*filters)


    total = await db.scalar(total_stmt) or 0

    # Выборка товаров с фильтрами и пагинацией
    # products_stmt = (
    #     select(ProductModel)
    #     .where(*filters)
    #     # .order_by(ProductModel.id)
    #     .order_by(sort_conditions)
    #     .offset((page - 1) * page_size)
    #     .limit(page_size)
    # )
    # items = (await db.scalars(products_stmt)).all()

    # Основной запрос (если есть поиск — добавим ранг в выборку и сортировку)
    if rank_col is not None:
        products_stmt = (
            select(ProductModel, rank_col)
            .where(*filters)
            .order_by(desc(rank_col), ProductModel.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        result = await db.execute(products_stmt)
        rows = result.all()
        items = [row[0] for row in rows]    # сами объекты
        # при желании можно вернуть ранг в ответе
        # ranks = [row.rank for row in rows]
    else:
        products_stmt = (
            select(ProductModel)
            .where(*filters)
            .order_by(ProductModel.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        items = (await db.scalars(products_stmt)).all()

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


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


# @router.post("/", response_model=ProductSchema, status_code=status.HTTP_201_CREATED)
# async def create_product(
#     product: ProductCreate,
#     db: AsyncSession = Depends(get_async_db),
#     current_user: UserModel = Depends(get_current_seller)
# ):
#     """
#     Создаёт новый товар, привязанный к текущему продавцу (только для 'seller').
#     """
#     # category_result = await db.scalars(
#     #     select(CategoryModel).where(CategoryModel.id == product.category_id, CategoryModel.is_active == True)
#     # )
#     # if not category_result.first():
#     #     raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")
#     await get_category(product.category_id, db)
#
#     db_product = ProductModel(**product.model_dump(), seller_id=current_user.id)
#     db.add(db_product)
#     await db.commit()
#     await db.refresh(db_product)  # Для получения id и is_active из базы
#     return db_product


@router.post("/", response_model=ProductSchema, status_code=status.HTTP_201_CREATED)
async def create_product(
        product: ProductCreate = Depends(ProductCreate.as_form),
        image: UploadFile | None = File(None),
        db: AsyncSession = Depends(get_async_db),
        current_user: UserModel = Depends(get_current_seller)
):
    """
    Создаёт новый товар, привязанный к текущему продавцу (только для 'seller').
    """

    category_result = await db.scalars(
        select(CategoryModel).where(CategoryModel.id == product.category_id,
                                    CategoryModel.is_active == True)
    )
    if not category_result.first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Category not found or inactive")

    # Сохранение изображения (если есть)
    image_url = await save_product_image(image) if image else None

    # Создание товара
    db_product = ProductModel(
        **product.model_dump(),
        seller_id=current_user.id,
        image_url=image_url,
    )

    db.add(db_product)
    await db.commit()
    await db.refresh(db_product)
    return db_product


# @router.put("/{product_id}", response_model=ProductSchema)
# async def update_product(
#     product_id: int,
#     product: ProductCreate,
#     db: AsyncSession = Depends(get_async_db),
#     current_user: UserModel = Depends(get_current_seller)
# ):
#     """
#     Обновляет товар, если он принадлежит текущему продавцу (только для 'seller').
#     """
#     result = await db.scalars(select(ProductModel).
#                               where(
#         ProductModel.id == product_id,
#         ProductModel.is_active == True)
#     )
#     db_product = result.first()
#
#     if not db_product:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
#     if db_product.seller_id != current_user.id:
#         raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only update your own products")
#     category_result = await db.scalars(
#         select(CategoryModel).where(CategoryModel.id == product.category_id, CategoryModel.is_active == True)
#     )
#     if not category_result.first():
#         raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Category not found or inactive")
#     await db.execute(
#         update(ProductModel).where(ProductModel.id == product_id).values(**product.model_dump())
#     )
#     await db.commit()
#     await db.refresh(db_product)  # Для консистентности данных
#     return db_product


@router.put("/{product_id}", response_model=ProductSchema)
async def update_product(
        product_id: int,
        product: ProductCreate = Depends(ProductCreate.as_form),
        image: UploadFile | None = File(None),
        db: AsyncSession = Depends(get_async_db),
        current_user: UserModel = Depends(get_current_seller)
):
    """
    Обновляет товар, если он принадлежит текущему продавцу (только для 'seller').
    """
    result = await db.scalars(
        select(ProductModel).where(ProductModel.id == product_id, ProductModel.is_active == True)
    )
    db_product = result.first()
    if not db_product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found")
    if db_product.seller_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="You can only update your own products")
    category_result = await db.scalars(
        select(CategoryModel).where(CategoryModel.id == product.category_id,
                                    CategoryModel.is_active == True)
    )
    if not category_result.first():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,
                            detail="Category not found or inactive")

    await db.execute(
        update(ProductModel).where(ProductModel.id == product_id).values(**product.model_dump())
    )

    if image:
        remove_product_image(db_product.image_url)
        db_product.image_url = await save_product_image(image)

    await db.commit()
    await db.refresh(db_product)
    return db_product


# @router.delete("/{product_id}", response_model=ProductSchema)
# async def delete_product(
#     product_id: int,
#     db: AsyncSession = Depends(get_async_db),
#     current_user: UserModel = Depends(get_current_seller)
# ):
#     """
#     Выполняет мягкое удаление товара, если он принадлежит текущему продавцу (только для 'seller').
#     """
#     result = await db.scalars(
#         select(ProductModel).where(ProductModel.id == product_id, ProductModel.is_active == True)
#     )
#     product = result.first()
#     if not product:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found or inactive")
#     if product.seller_id != current_user.id:
#         raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You can only delete your own products")
#     await db.execute(
#         update(ProductModel).where(ProductModel.id == product_id).values(is_active=False)
#     )
#     await db.commit()
#     await db.refresh(product)  # Для возврата is_active = False
#     return product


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

    remove_product_image(product.image_url)

    await db.execute(
        update(ProductModel).where(ProductModel.id == product_id).values(image_url=None,
                                                                         is_active=False)
    )

    await db.commit()
    await db.refresh(product)
    return product

