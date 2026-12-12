import os
from pathlib import Path
from urllib.parse import urlparse, unquote

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
ALLOWED_HOSTS = os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "rest_framework", "accounts", "campuses", "marketplace", "orders", "delivery", "finance", "extended",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
if os.getenv("RENDER") or os.getenv("SERVE_STATIC_FILES") == "1":
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
# Staging middleware is async-capable and becomes a pass-through when disabled.
MIDDLEWARE.insert(1, "config.staging.StagingAccessMiddleware")
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True,
              "OPTIONS": {"context_processors": ["django.template.context_processors.request",
              "django.contrib.auth.context_processors.auth", "django.contrib.messages.context_processors.messages"]}}]
DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql",
    "NAME": os.getenv("POSTGRES_DB", "nestly"), "USER": os.getenv("POSTGRES_USER", "nestly"),
    "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""), "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
    "PORT": os.getenv("POSTGRES_PORT", "5432"), "CONN_MAX_AGE": 0,
    "OPTIONS": {"pool": {"min_size": 0, "max_size": int(os.getenv("DB_POOL_MAX_SIZE", "12")), "timeout": 5}}}}
if os.getenv("DATABASE_URL"):
    db = urlparse(os.environ["DATABASE_URL"])
    DATABASES["default"].update(NAME=unquote(db.path.lstrip("/")), USER=unquote(db.username or ""), PASSWORD=unquote(db.password or ""), HOST=db.hostname, PORT=db.port or 5432)
    DATABASES["default"]["OPTIONS"]["sslmode"] = os.getenv("DATABASE_SSLMODE", "require")
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"}]
LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Lagos"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
ASGI_APPLICATION = "config.asgi.application"
REST_FRAMEWORK = {"DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"]}
CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = "Africa/Lagos"
# Explicit opt-in mapping only. Beat deployment and service actors are configured separately.
import json
NESTLY_FINANCE_SERVICE_ACTORS = json.loads(os.getenv("NESTLY_FINANCE_SERVICE_ACTORS", "{}"))
CELERY_BEAT_SCHEDULE = {}
if NESTLY_FINANCE_SERVICE_ACTORS:
    from celery.schedules import crontab
    CELERY_BEAT_SCHEDULE = {
        "saver-dispatch": {"task":"finance.automation.scheduled_finance","schedule":crontab(),"args":["saver"]},
        "weekly-drafts": {"task":"finance.automation.scheduled_finance","schedule":crontab(hour=0,minute=5,day_of_week="mon"),"args":["weekly"]},
    }
CHANNEL_LAYERS = {"default": {"BACKEND": "channels_redis.core.RedisChannelLayer", "CONFIG": {"hosts": [CELERY_BROKER_URL]}}}
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
if os.getenv("RENDER"):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^health/(live|ready)/$"]
X_FRAME_OPTIONS = "DENY"

# Use R2 in production; local storage is for development and isolated tests.
MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
if os.getenv("R2_BUCKET_NAME"):
    STORAGES = {
        "default": {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": {
            "bucket_name": os.environ["R2_BUCKET_NAME"],
            "access_key": os.environ["R2_ACCESS_KEY_ID"],
            "secret_key": os.environ["R2_SECRET_ACCESS_KEY"],
            "endpoint_url": os.environ["R2_ENDPOINT_URL"],
            "region_name": "auto",
            "custom_domain": os.environ["R2_PUBLIC_DOMAIN"],
            "querystring_auth": False,
            "file_overwrite": False,
        }},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if x.strip()]

# Bounded per-worker public projection cache; not used for authorization, checkout or finance.
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "nestly-default"},
    "public_catalogue": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "nestly-public-catalogue", "TIMEOUT": 2, "OPTIONS": {"MAX_ENTRIES": 512}},
}

INSTALLED_APPS += ["experience"]
