"""Celery application instance and autodiscovery for project tasks."""

import os

from celery import Celery

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault(key="DJANGO_SETTINGS_MODULE", value="core.settings")

# Create a Celery app instance
app: Celery = Celery(name="market_watch")

# Configure Celery using Django settings
app.config_from_object(obj="django.conf:settings", namespace="CELERY")

# Discover Beat/scheduled tasks (tasks.py) and operator delayed jobs (delayed.py).
app.autodiscover_tasks()
app.autodiscover_tasks(related_name="delayed")
