"""Ошибки, требующие дополнительных действий пользователя."""

from __future__ import annotations

from decimal import Decimal


from django.core.exceptions import ValidationError


class PriceConfirmationRequired(ValidationError):
    """Запросить согласие на изменение стоимости бронирования."""

    def __init__(
        self,
        *,
        current_total_price: Decimal,
        proposed_total_price: Decimal,
    ) -> None:
        self.current_total_price = current_total_price
        self.proposed_total_price = proposed_total_price

        super().__init__(
            "The booking price will change. Please confirm the new price.",
            code="price_confirmation_required",
        )