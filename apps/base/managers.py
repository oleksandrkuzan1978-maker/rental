# Общие операции удаления и выборки записей.
"""Provide permission-checked deletion and querysets for deletion states."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from apps.users.models import User


from django.db import models, transaction


class DeleteQuerySet(models.QuerySet):
    # Физическое удаление записей с проверкой прав.
    """Require a superuser actor when permanently deleting a queryset."""

    def full_delete(self, *, actor: User | AnonymousUser | None) -> tuple[int, dict[str, int]]:
        # Физически удалить выборку от имени суперпользователя.
        """Permanently delete selected records after checking superuser permissions."""
        from .services.access import require_superuser

        require_superuser(actor)
        return super().delete() # удаляет выборку QuerySet

    def delete(self, *, actor: User | AnonymousUser | None = None) -> tuple[int, dict[str, int]]:
        # По умолчанию разрешать физическое удаление только суперюзеру.
        """Route ordinary queryset deletion through the permanent-deletion permission check."""
        return self.full_delete(actor=actor)


class SoftDeleteQuerySet(DeleteQuerySet):
    # Выборки моделей, поддерживающих мягкое удаление.
    """Soft-delete selected records through each model's business rules."""

    @transaction.atomic
    def soft_delete(self, *, actor: User | AnonymousUser | None) -> tuple[int, dict[str, int]]:
        # Удалить записи через общие проверки бизнес-правил.
        """Soft-delete records in primary-key order within one transaction."""
        total = 0
        details = {}

        for obj in self.order_by("pk"):
            count, labels = obj.delete(actor=actor)
            total += count

            for label, value in labels.items():
                details[label] = details.get(label, 0) + value

        return total, details

    def delete(self, *, actor: User | AnonymousUser | None = None) -> tuple[int, dict[str, int]]:
        # Обычное удаление выборки считать мягким.
        """Treat ordinary queryset deletion as soft deletion."""
        return self.soft_delete(actor=actor)


class AllObjectsManager(models.Manager.from_queryset(SoftDeleteQuerySet)):
    # Все записи, включая мягко удалённые.
    """Return both active and soft-deleted records."""


class ActiveObjectsManager(AllObjectsManager):
    # Только неудалённые записи.
    """Return only records whose deletion timestamp is empty."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        # Исключить записи с заполненной датой удаления.
        """Exclude soft-deleted records from the queryset."""
        return super().get_queryset().filter(
            deleted_at__isnull=True,
        )


class DeletedObjectsManager(AllObjectsManager):
    # Только мягко удалённые записи.
    """Return only records with a deletion timestamp."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        # Выбрать записи с заполненной датой удаления.
        """Restrict the queryset to soft-deleted records."""
        return super().get_queryset().filter(
            deleted_at__isnull=False,
        )

