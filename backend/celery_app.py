import os
from celery import Celery

# Initialize the Celery application
# Using Redis as both the broker (message queue) and the result backend
celery_app = Celery(
    "facetrack",
    broker="redis://localhost:6379/0",
    backend="redis://localhost:6379/0",
    include=["backend.video_processor"]
)

# Optional configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)
