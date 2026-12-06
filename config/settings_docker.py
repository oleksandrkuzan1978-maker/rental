"""Keep local settings unchanged and share API throttling across container workers."""
from .settings import *  # noqa: F403

DEBUG = False
DATABASES["default"]["CONN_MAX_AGE"] = 60
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "rental_cache",
    },
}
REST_FRAMEWORK = {**REST_FRAMEWORK, "NUM_PROXIES": 1}
