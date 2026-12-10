# Настройки Django, приложений, API и базы данных проекта rental.
#
# Параметры окружения загружаются из .env. Для базы можно выбрать
# MySQL, иначе используется SQLite.
"""Configure the database, API, authentication, logging, and installed applications."""

import os
import environ
from pathlib import Path

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / '.env')

# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')

# SECURITY WARNING: don't run with debug turned on in production!

ALLOWED_HOSTS = env.list(
    'ALLOWED_HOSTS',
    default=['127.0.0.1', 'localhost'],)


# HTTPS terminates at the trusted local reverse proxy in production.
# Enable this only when Django is reachable exclusively through that proxy.
if env.bool("TRUST_PROXY_HTTPS", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=False)
SESSION_COOKIE_SECURE = env.bool("SESSION_COOKIE_SECURE", default=not DEBUG)
CSRF_COOKIE_SECURE = env.bool("CSRF_COOKIE_SECURE", default=not DEBUG)
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=0)

# Application definition

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'rest_framework',
    'django_filters',
    'drf_yasg',

    'apps.base.apps.BaseConfig',
    'apps.users.apps.UsersConfig',
    'apps.static.apps.StaticConfig',
    'apps.reviews.apps.ReviewsConfig',
    'apps.bookings.apps.BookingsConfig',
    'apps.analytics.apps.AnalyticsConfig',
    'apps.rental_auth.apps.RentalAuthConfig',
    'apps.listings.apps.ListingsConfig',
    'rest_framework_simplejwt.token_blacklist',  # для возможности отзыва refresh-токенов
]

MIDDLEWARE = [
    'logs.middleware.RequestLoggingMiddleware',

    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

REST_FRAMEWORK = {'EXCEPTION_HANDLER': 'apps.base.api_errors.api_exception_handler',
'DEFAULT_FILTER_BACKENDS': ('django_filters.rest_framework.DjangoFilterBackend',
                                              'rest_framework.filters.SearchFilter',
                                              'rest_framework.filters.OrderingFilter',),
              'DEFAULT_PAGINATION_CLASS': 'pagination.RentalPageNumberPagination',
              'DEFAULT_AUTHENTICATION_CLASSES': [
                    'rest_framework_simplejwt.authentication.JWTAuthentication',
              ],
              "DEFAULT_PERMISSION_CLASSES": [
                    "rest_framework.permissions.IsAuthenticated",],
             'DEFAULT_THROTTLE_CLASSES': [
                     'rest_framework.throttling.AnonRateThrottle',
                     'rest_framework.throttling.UserRateThrottle'
                 ],
            'DEFAULT_THROTTLE_RATES': {
                    'anon': '60/m',
                    'user': '120/m',

                    'auth': '10/m', # юзер может совершить не более 10 попыток залогинится в минуту

                    'booking_hour': '30/hour',
                    'listing_create': '30/hour',
                },
              }

from datetime import timedelta

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=1),
    'ROTATE_REFRESH_TOKENS': True, # при refresh генерить новый refresh
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'CHECK_REVOKE_TOKEN': True, # Если юзер поменял пароль, то старый токен будет не действителен
}

SWAGGER_SETTINGS = {
    "DEFAULT_AUTO_SCHEMA_CLASS": "apps.base.swagger.RentalAutoSchema",
    "DEFAULT_FILTER_INSPECTORS": [
        "apps.base.swagger.RentalFilterInspector",
        "drf_yasg.inspectors.CoreAPICompatInspector",
    ],
    "USE_SESSION_AUTH": False,
    "SECURITY_DEFINITIONS": {
        "Bearer": {
            "type": "apiKey",
            "name": "Authorization",
            "in": "header",
            "description": "Enter: Bearer <access_token>",
        },
    },
}

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates']
        ,
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases
if env.bool('MYSQL', default=False):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.mysql',
            'NAME': env('DB_NAME'),
            'USER': env('DB_USER'),
            'PASSWORD': env('DB_PASSWORD'),
            'HOST': env('DB_HOST', default="localhost"),
            'PORT': env('DB_PORT', default="3306"),
            'OPTIONS': {'charset': 'utf8mb4'},
            'CONN_MAX_AGE': env.int('DB_CONN_MAX_AGE', default=0),
            'CONN_HEALTH_CHECKS': True,
        },
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        },
    }


# Share throttling across workers when the existing database cache is enabled.
if env.bool("USE_DB_CACHE", default=False):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "rental_cache",
        },
    }

REST_FRAMEWORK["NUM_PROXIES"] = env.int("NUM_PROXIES", default=0)

AUTH_USER_MODEL = "users.User"


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = 'en-us'
LANGUAGES = [
    ('ua', 'Украинский'),
    ('ru', 'Русский'),
    ('en', 'English'),
    ('de', 'Deutsch'),
]
TIME_ZONE = 'Europe/Berlin'

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = '/static/'
STATIC_ROOT = Path(env('STATIC_ROOT', default=str(BASE_DIR / 'staticfiles')))
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}
# Activate real delivery explicitly; development keeps its console mailer.
if env.bool("SMTP_ENABLED", default=False):
    smtp_use_ssl = env.bool("SMTP_USE_SSL", default=False)
    MAILERS = {
        "default": {
            "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
            "OPTIONS": {
                "host": env("SMTP_HOST"),
                "port": env.int("SMTP_PORT", default=465 if smtp_use_ssl else 587),
                "username": env("SMTP_USER", default=""),
                "password": env("SMTP_PASSWORD", default=""),
                "use_ssl": smtp_use_ssl,
                "use_tls": env.bool("SMTP_USE_TLS", default=not smtp_use_ssl),
                "timeout": 15,
            },
        },
    }
    DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")

# DEFAULT_FROM_EMAIL = "Rental <noreply@example.com>"


# Для настоящей доставки настроить SMTP, например для подключения через STARTTLS:
# MAILERS = {
#     "default": {
#         "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
#         "OPTIONS": {
#             "host": env("SMTP_HOST"),
#             "port": env.int("SMTP_PORT", default=587),
#             "username": env("SMTP_USER"),
#             "password": env("SMTP_PASSWORD"),
#             "use_tls": True,
#             "timeout": 15,
#         },
#     },
# }
#
# DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")

LOG_LEVEL = env("LOG_LEVEL", default="INFO").upper()
LOG_TO_FILE = env.bool("LOG_TO_FILE", default=DEBUG)
SQL_LOGGING = env.bool("SQL_LOGGING", default=False)

LOGS_DIR = BASE_DIR / 'logs'

if LOG_TO_FILE:
    LOGS_DIR.mkdir(exist_ok=True)


http_request_log = {
    'handlers': ['http_request_file'],
    'level': 'DEBUG',
    'propagate': False,
}


request_file_log = {
    'level': 'DEBUG',
    'class': 'logging.handlers.RotatingFileHandler',
    'formatter': 'file',
    'maxBytes': 1024 * 1024 * 3,
    'backupCount': 3,
    'encoding': 'utf8',
    "delay": True,
}


LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,

    'formatters': {

        'colored': {
            '()': 'colorlog.ColoredFormatter',

            'format': (
                '{log_color}{levelname}: '
                '[{asctime}] [{name}] - {message}'
            ),

            'style': '{',
            'datefmt': '%H:%M:%S',

            'log_colors': {
                'DEBUG': 'white',
                'INFO': 'green',
                'WARNING': 'yellow',
                'ERROR': 'red',
                'CRITICAL': 'bold_red,bg_white',
            },
        },

        'file': {
            'format': (
                '{levelname}: [{asctime}] '
                '[{name}] - {message}'
            ),
            'style': '{',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
    },

    'handlers': {

        'console': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',
            'formatter': 'colored',
            "stream": "ext://sys.stdout",
        },

        'db_request_file': {
            **request_file_log,
            'filename': LOGS_DIR / 'db_logs.log',
        },

        'http_request_file': {
            **request_file_log,
            'filename': LOGS_DIR / 'http_logs.log',
        },

        'app_file': {
            **request_file_log,
            'filename': LOGS_DIR / 'app_logs.log',
        },
    },

    'loggers': {

        # HTTP-ошибки Django
        'django.request': {
            **http_request_log,
            'handlers': [
                'http_request_file',
                'console',
            ],
        },

        # Собственный HTTP-логгер middleware
        'http': http_request_log,

        # SQL-запросы
        'django.db.backends': {
            'handlers': ['db_request_file'],
            'level': 'DEBUG' if SQL_LOGGING else 'WARNING',
            'propagate': False,
        },

        # События безопасности Django
        'django.security': {
            'handlers': [
                'http_request_file',
                'console',
            ],
            'level': 'WARNING',
            'propagate': False,
        },

        # Все собственные приложения проекта
        'apps': {
            'handlers': ['console', 'app_file'],
            'level': LOG_LEVEL,
            'propagate': False,
        },
    },
}

if not LOG_TO_FILE:
    for name in ("db_request_file", "http_request_file", "app_file"):
        LOGGING["handlers"].pop(name)

    for logger_settings in LOGGING["loggers"].values():
        logger_settings["handlers"] = ["console"]

LOGGING["root"] = {
    "handlers": (
        ["console", "app_file"]
        if LOG_TO_FILE
        else ["console"]
    ),
    "level": "WARNING",
}
