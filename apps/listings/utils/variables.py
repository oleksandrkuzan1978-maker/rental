"""Define listing defaults, owner review times, upload limits, and storage quotas."""

from datetime import time, timedelta
from decimal import Decimal

DEFAULT_CHECK_IN_TIME = time(hour=14, minute=0)  # час начала срока бронирования
DEFAULT_CHECK_OUT_TIME = time(hour=11, minute=0) # час окончания срока бронирования

DEFAULT_OWNER_REVIEW_HOURS = 0.5  # 30 минут на ручное рассмотрение заявки.
MIN_OWNER_REVIEW_TIME = timedelta(minutes=1)
MAX_OWNER_REVIEW_TIME = timedelta(hours=48)

MAX_ROOMS = 20 # Максимально возможное кол-во комнат

MAX_FILES_PER_LISTING = 7 # Максимальное количество файлов (картинок) объявления

MIN_PRICE_PER_NIGHT = Decimal("10.00") # минимально допустимая цена проживания за ночь (поле price_per_night)

ALLOWED_EXTENSIONS = ["jpg", "jpeg", "png", "webp"]

MAX_FILE_SIZE = 5 * 1024 * 1024
MAX_ACCOUNT_STORAGE = 200 * 1024 * 1024 # квота общего объёма хранилища аккаунта

MAX_IMAGE_PIXELS = 24_000_000 # ограничение по кол-ву пикселей
MAX_IMAGE_SIDE = 8_000 # Ограничение стороны дополнительно исключает изображения
                       # с необычными пропорциями, например 1 × 100000.
LISTING_VIEW_INTERVAL = 30 * 60  # 30 минут
