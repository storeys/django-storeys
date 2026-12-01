"""Settings for the exporter tests. Not a project to deploy."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = "django-storeys-test"
DEBUG = True
ALLOWED_HOSTS = ["*"]
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
ROOT_URLCONF = "tests.urls"
STATIC_URL = "/static/"

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "storeys",
    "tests.sample.app",
    "tests.sample.receipts",
    "tests.sample.notes",
    "tests.sample.behavior",
    "tests.sample.hidden",
]

MIDDLEWARE = []

TEMPLATES = [
    {
        "BACKEND": "storeys.jinja2.StoreysJinja2",
        "APP_DIRS": True,
        "OPTIONS": {"environment": "storeys.jinja2.environment"},
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    }
}

STOREYS = {
    "APPS": ["app", "receipts", "notes"],
    "VIEWS": [],
    "HASHCONF": "tests.sample.hashes.urls",
}
