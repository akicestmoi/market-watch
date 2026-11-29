"""
WSGI config for core project.

It exposes the WSGI callable as a module-level variable named 'application'.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os

from django.core.handlers.wsgi import WSGIHandler
from django.core.wsgi import get_wsgi_application

os.environ.setdefault(key="DJANGO_SETTINGS_MODULE", value="core.settings")

application: WSGIHandler = get_wsgi_application()
