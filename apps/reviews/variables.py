# Настройки создания отзывов.
"""Define the period during which a completed booking may be reviewed."""
from datetime import timedelta

REVIEW_CREATION_PERIOD = timedelta(days=30)