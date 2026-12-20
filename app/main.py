import time

from fastapi import FastAPI, Request

from app.routers import categories, products, users, reviews, cart, orders, payments

from fastapi.staticfiles import StaticFiles  # Для медиа


# Добавляем Middleware по таймингу исполнения запросов
class TimingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        start_time = time.time()
        await self.app(scope, receive, send)
        duration = time.time() - start_time
        print(f"Request duration: {duration:.10f} seconds")


# Создаём приложение FastAPI
app = FastAPI(
    title="FastAPI Интернет-магазин",
    version="0.1.0",
)

# Подключаем Middleware. Теперь при каждой отправке запросов, будет видно время их выполнения.
app.add_middleware(TimingMiddleware)

# Либо это можно сделать через отдельную функцию и декоратор (делать app.add_middleware не надо)
# @app.middleware("http")
# async def modify_request_response_middleware(request: Request, call_next):
#     start_time = time.time()
#     response = await call_next(request)
#     duration = time.time() - start_time
#     print(f"Request duration: {duration:.10f} seconds")
#     return response


# Подключаем маршруты категорий и товаров
app.include_router(categories.router)
app.include_router(products.router)
app.include_router(users.router)
app.include_router(reviews.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(payments.router)

# Для медиа

app.mount("/media", StaticFiles(directory="media"), name="media")


# Корневой эндпоинт для проверки
@app.get("/")
async def root() -> dict:
    """
    Корневой маршрут, подтверждающий, что API работает.
    """
    return {"message": "Добро пожаловать в API интернет-магазина!"}
