# Ошибки, требующие дополнительных действий пользователя.
"""Define booking errors that require a separate client response."""

from __future__ import annotations

from decimal import Decimal


from django.core.exceptions import ValidationError


class PriceConfirmationRequired(ValidationError):
    # Запросить согласие на изменение стоимости бронирования.
    """Report a recalculated price that requires the tenant's explicit acceptance."""

    def __init__(
        self,
        *,
        current_total_price: Decimal,
        proposed_total_price: Decimal,
    ) -> None:
        """Store the previous and proposed totals with the price-confirmation error."""
        self.current_total_price = current_total_price
        self.proposed_total_price = proposed_total_price

        super().__init__(
            "The booking price will change. Please confirm the new price.",
            code="price_confirmation_required",
        )