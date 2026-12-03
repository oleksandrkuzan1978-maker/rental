"""Настройки Django, приложений, API и базы данных проекта rental.

Параметры окружения загружаются из .env. Для базы можно выбрать
MySQL, иначе используется SQLite.
"""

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
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    # Подключение middleware settings.py
    'logs.middleware.RequestLoggingMiddleware'
]

REST_FRAMEWORK = {'DEFAULT_FILTER_BACKENDS': ('django_filters.rest_framework.DjangoFilterBackend',
                                              'rest_framework.filters.SearchFilter',
                                              'rest_framework.filters.OrderingFilter',),
              'DEFAULT_PAGINATION_CLASS': 'pagination.RentalPageNumberPagination',
              'DEFAULT_AUTHENTICATION_CLASSES': [
                    'rest_framework_simplejwt.authentication.JWTAuthentication',

                  #"rest_framework.authentication.SessionAuthentication",
                  # 'rest_framework.authentication.BasicAuthentication',
                  # 'rest_framework.authentication.TokenAuthentication',
              ],
              "DEFAULT_PERMISSION_CLASSES": [
                    "rest_framework.permissions.IsAuthenticated",],
             'DEFAULT_THROTTLE_CLASSES': [
                     'rest_framework.throttling.AnonRateThrottle',
                     'rest_framework.throttling.UserRateThrottle'
                 ],
            'DEFAULT_THROTTLE_RATES': {
                    'anon': '100/m',
                    'user': '100/m',

                    'auth': '10/m', # юзер может совершить не более 10 попыток залогинится в минуту

                    'booking_hour': '30/hour',
                    'listing_create': '30/hour',
                },
              }

from datetime import timedelta

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=100),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=100),
    'ROTATE_REFRESH_TOKENS': True, # при refresh генерить новый refresh
    'BLACKLIST_AFTER_ROTATION': True,
    'UPDATE_LAST_LOGIN': True,
    'CHECK_REVOKE_TOKEN': True, # Если юзер поменял пароль, то старый токен будет не действителен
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
        },
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        },
    }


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

STATIC_URL = 'static/'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    'default': {
        'BACKEND': 'django.core.mail.backends.console.EmailBackend',
    },
}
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

LOGS_DIR = BASE_DIR / 'logs'
LOGS_DIR.mkdir(exist_ok=True)

http_request_log = {
            'handlers': ['http_request_file'],
            'level': 'DEBUG',
            'propagate': False,
        }
request_file_log = {'level': 'DEBUG',
            'class': 'logging.handlers.RotatingFileHandler',
            'formatter': 'sql',
            'maxBytes': 1024 * 1024 * 3,
            'backupCount': 3, # хранить до 5 резервных файлов.
            'encoding': 'utf8',}

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,

    'formatters': {
'colored': {
        '()': 'colorlog.ColoredFormatter',
    'format': '{log_color} {levelname}: [{asctime}] - {message}',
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

        'sql': {
            'format': '{levelname}: [{asctime}] - {message}',
            'style': '{',
            'datefmt': '%H:%M:%S',
        }
    },

    'handlers': {
        'console': {
            'level': 'DEBUG',
            'class': 'logging.StreamHandler',
            'formatter': 'colored',

        },
        'db_request_file': {
            **request_file_log,
            'filename': LOGS_DIR / 'db_logs.log',
        },
        'http_request_file': {
            **request_file_log,
            'filename': LOGS_DIR / 'http_logs.log',
        },

    },
    'loggers': {
        # Отвечает за общие сообщения Django: системные события,
        # предупреждения и другие сообщения фреймворка
        # 'django': {
        # 'handlers': ['console'],
        # 'level': 'DEBUG',
        # },

        # Отвечает за сообщения, связанные с обработкой HTTP-запросов и ошибками при их выполнении
        'django.request': http_request_log,
        # Собственный логгер. Отвечает за сообщения, связанные с обработкой HTTP-запросов
        'http': http_request_log,

        # Отвечает за сообщения, связанные с работой шаблонов Django
        'django.template': {
        },

        # Отвечает за SQL-запросы к базе данных
        'django.db.backends': {
            'handlers': ['db_request_file'],
            'level': 'DEBUG',
            'propagate': False,
        },
        "apps.task.notifications": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
},

    }
}