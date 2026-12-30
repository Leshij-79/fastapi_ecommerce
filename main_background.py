from datetime import datetime, timezone, timedelta

from celery.schedules import crontab
from fastapi import FastAPI
from celery import Celery
from task_background import call_background_task

app = FastAPI()

celery = Celery(
    __name__,
    broker='redis://127.0.0.1:6379/0',
    backend='redis://127.0.0.1:6379/0',
    broker_connection_retry_on_startup=True
)


@app.get("/")
async def hello_world(message: str):
    call_background_task.delay(message)
    # Задержка выполнения задачи 60*5 секунд
    call_background_task.apply_async(args=[message], countdown=60 * 5)
    # Выполнение задачи по расписанию в указанное время
    task_datetime = datetime.now(timezone.utc) + timedelta(minutes=10)
    call_background_task.apply_async(args=[message], eta=task_datetime)
    return {'message': 'Hello World!'}


# Для периодического запуска задачи нужен celery-beat
# Запуск задачи call_background_task каждые 60 секунд
# Функция для запуска указывается как <имя модуля>.<имя функции>
celery.conf.beat_schedule = {
    'run-me-background-task': {
        'task': 'task_background.call_background_task',
        'schedule': 60.0,
        'args': ('Test text message',)
    }
}

# Также есть еще один способ работать с запланированными задачами,
# это использовать Crontab Schedules из Celery Вeat
# Запуск task_backgound.call_background_task каждый день в 7:00
celery.conf.beat_schedule = {
    'run-me-background-task': {
        'task': 'task_background.call_background_task',
        'schedule': crontab(hour=7, minute=0),
        'args': ('Test text message',)
    }
}