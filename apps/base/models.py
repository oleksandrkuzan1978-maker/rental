"""Абстрактные модели """

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from django.contrib.auth.models import AnonymousUser
    from apps.users.models import User

from django.db import models
import uuid

from .managers import AllObjectsManager, DeletedObjectsManager, ActiveObjectsManager

class UUIDModel(models.Model):
    """Абстрактная модель с автоматически создаваемым UUID."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        """Настройки абстрактной модели идентификатора."""

        abstract = True


class TimeStampModel(models.Model):
    """Абстрактная модель с датами создания и последнего обновления."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        """Настройки абстрактной модели двух временных меток."""

        abstract = True


class ProtectedDeleteModel(models.Model):
    """Разрешить физическое удаление только суперпользователю."""

    class Meta:
        abstract = True

    def full_delete(
        self, using: str | None = None, keep_parents: bool = False,
        *, actor: User | AnonymousUser | None = None,
    ) -> tuple[int, dict[str, int]]:
        """Физически удалить объект после проверки прав."""
        from .services.access import require_superuser

        require_superuser(actor)

        return super().delete(  # Удаляет экземпляр модели (запись)
            using=using,
            keep_parents=keep_parents,
        )

    def delete(
        self, using: str | None = None, keep_parents: bool = False,
        *, actor: User | AnonymousUser | None = None,
    ) -> tuple[int, dict[str, int]]:
        """Для моделей без мягкого удаления выполнить полное удаление."""
        return self.full_delete(
            using=using,
            keep_parents=keep_parents,
            actor=actor,
        )


class SoftDeleteModel(ProtectedDeleteModel):
    """Объект с мягким удалением через общие бизнес-проверки."""

    deleted_at = models.DateTimeField(null=True, blank=True)
    restore_requires_superuser = models.BooleanField(default=False, editable=False)

    objects = ActiveObjectsManager()
    all_objects = AllObjectsManager()
    deleted_objects = DeletedObjectsManager()

    class Meta:
        abstract = True
        base_manager_name = "all_objects" # Позволяет Django получать связанные записи, даже если они удалены. Например,
                                            # историческая бронь должна продолжать иметь доступ
                                            # к своему удалённому объявлению.
        default_manager_name = "all_objects" # сохраняет полную видимость записей для стандартных проверок уникальности,
                                             # административной панели и других механизмов Django.

    def delete(
        self, using: str | None = None, keep_parents: bool = False,
        *, actor: User | AnonymousUser | None = None,
    ) -> tuple[int, dict[str, int]]:
        """Мягко удалить объект от имени переданного пользователя."""
        from .services.deletion import soft_delete_object

        if using not in (None, "default"):
            raise ValueError("Удаление рассчитано на базу default.")

        return soft_delete_object(obj=self, actor=actor)

    def soft_delete(self, *, actor: User | AnonymousUser | None) -> tuple[int, dict[str, int]]:
        """Явное название операции мягкого удаления."""
        return self.delete(actor=actor)

    def restore(
        self, *, actor: User | AnonymousUser | None,
        warnings: list[dict[str, str]] | None = None,
    ) -> SoftDeleteModel:
        """Восстановить запись с проверкой прав и связанных объектов."""
        from .services.restoration import restore_object

        return restore_object(obj=self, actor=actor,  warnings=warnings,)