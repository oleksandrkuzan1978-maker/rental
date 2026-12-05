# Автоматическое отклонение просроченных заявок.
"""Process overdue owner-review requests and bookings eligible for completion."""

from __future__ import annotations

from typing import Any

import logging

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import expire_booking, complete_booking
from apps.bookings.utils.choices import Status
from apps.bookings.utils.variables import MAINTENANCE_BATCH_SIZE

logger = logging.getLogger(__name__)

# Для автоматического запуска команды надо в Планировщике заданий Windows создать задачу.
# Для ручного запуска можно командную строку: python manage.py expire_bookings

class Command(BaseCommand):
    # Обработать порцию заявок с истёкшим сроком рассмотрения.
    """Process bounded batches of expired requests and completed stays."""

    def handle(self, *args: str, **options: Any) -> None:
        # Выбрать просроченные заявки и обработать каждую отдельно.
        """Reject overdue requests, complete eligible stays, and report database failures."""

        booking_ids = list(
            Booking.objects.filter(
                status=Status.PENDING,
                review_deadline__lte=timezone.now(),
            )
            .order_by("review_deadline", "pk")
            .values_list(
                "pk",
                flat=True,
            )[:MAINTENANCE_BATCH_SIZE]
        )
        errors = 0
        for booking_id in booking_ids:
            try:
                expire_booking(booking_id=booking_id)
            except Booking.DoesNotExist:
                # Запись могла исчезнуть после получения списка.
                continue

            except DatabaseError as error:
                errors += 1

                logger.exception("Failed to expire booking: booking_id=%s",booking_id,)

                self.stderr.write(f"Failed to process booking {booking_id}: {error}")
        today = timezone.localdate(
            timezone.now(),
            timezone.get_default_timezone(),
        )

        completed_candidates = list(
            Booking.objects.filter(
                status=Status.CONFIRMED,
                end_date__lte=today,
            )
            .order_by("end_date", "listing__check_out_time", "pk")
            .values_list("pk", flat=True)[:MAINTENANCE_BATCH_SIZE]
        )

        for booking_id in completed_candidates:
            try:
                complete_booking(booking_id=booking_id)

            except Booking.DoesNotExist:
                continue

            except DatabaseError as error:
                errors += 1

                logger.exception("Failed to complete booking: booking_id=%s",booking_id,)

                self.stderr.write(
                    f"Failed to complete booking {booking_id}: {error}"
                )

        if errors:
            raise CommandError(f"Unprocessed requests: {errors}. "
                                "The next run will retry.")
        self.stdout.write(self.style.SUCCESS("Successfully expired bookings."))
