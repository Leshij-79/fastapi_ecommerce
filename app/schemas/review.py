from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict


class ReviewCreate(BaseModel):
    """
    Модель для создания и обновления отзыва.
    Используется в POST и PUT запросах.
    """
    user_id: int = Field(..., description="ID пользователя, добавившего отзыв")
    product_id: int = Field(..., description="ID товара, к которому создан отзыв")
    comment: str | None = Field(..., description="Содержание отзыва")
    grade: int = Field(..., ge=1, le=5, description="Оценка товара, указанная в отзыве")


class ReviewSchema(BaseModel):
    """
    Модель для ответа с данными отзыва.
    Используется в GET-запросах.
    """
    id: int = Field(..., description="Уникальный идентификатор отзыва")
    user_id: int = Field(..., description="ID пользователя, добавившего отзыв")
    product_id: int = Field(..., description="ID товара, к которому создан отзыв")
    comment: str | None = Field(..., description="Содержание отзыва")
    comment_date: datetime = Field(..., description="Дата и время создания отзыва")
    grade: int = Field(..., ge=1, le=5, description="Оценка товара, указанная в отзыве")
    is_active: bool = Field(..., description="Активность товара")

    model_config = ConfigDict(from_attributes=True)
