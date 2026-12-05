# Операции с вложениями объявлений.
"""Validate and save listing attachments with consistent record locks."""
from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

from django.core.exceptions import PermissionDenied
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from apps.base.services.access import lock_active_user
from apps.users.models import User
from apps.listings.models import Listing, ListingFile
from .variables import MAX_FILES_PER_LISTING, MAX_ACCOUNT_STORAGE

if TYPE_CHECKING:
    from django.core.files.base import File


@transaction.atomic
def save_listing_file(*, attachment: ListingFile) -> ListingFile:
    # Сохранить неудалённое вложение с проверкой состояния и лимита.
    """Lock the owner and listing before saving an attachment from the admin workflow."""
    #блокировка аккаунта владельца
    owner_id = Listing.all_objects.values_list(
        "user_id", flat=True,
    ).get(pk=attachment.listing_id)

    User.all_objects.select_for_update().get(pk=owner_id)
    #блокировкой объявления
    listing = Listing.all_objects.select_for_update().get(
        pk=attachment.listing_id,
    )

    return _save_locked_listing_file(listing=listing, attachment=attachment)


def _save_locked_listing_file(
    *, listing: Listing, attachment: ListingFile,
) -> ListingFile:
    # Сохранить вложение после блокировки владельца и объявления.
    #
    # Вызывать только внутри транзакции с уже полученными блокировками.
    """Validate and save an attachment while its owner and listing are locked.

    Call only within the transaction that acquired those locks. Existing
    attachments are locked after the listing. Account storage is checked only
    when new file content is being uploaded, not when a title is changed.

    Args:
        listing: The listing whose database row is already locked.
        attachment: The new or edited attachment to validate and save.

    Returns:
        The saved attachment.

    Raises:
        ValidationError: Deletion state, limits, missing content, or file validation
            prevents the attachment from being saved.
    """
    if listing.deleted_at is not None:
        raise ValidationError(
            _("Files cannot be saved for a deleted listing.")
        )

    if attachment.deleted_at is not None:
        raise ValidationError(
            _("A deleted file cannot be modified.")
        )

    if not attachment._state.adding:
        current = ListingFile.all_objects.select_for_update().get(
            pk=attachment.pk,
            listing_id=listing.pk,
        )

        if current.deleted_at is not None:
            raise ValidationError(
                _("A deleted file cannot be modified.")
            )

    other_files = ListingFile.objects.filter(listing=listing).exclude(
        pk=attachment.pk,
    )

    if other_files.count() >= MAX_FILES_PER_LISTING:
        raise ValidationError(
            _(f"You can attach a maximum of {MAX_FILES_PER_LISTING} files to a single listing."),
            code="listing_file_limit",
        )
    if not attachment.file._committed: #_committed — внутренний признак Django: False означает, что файл
        # ещё не сохранён в хранилище. Здесь он нужен, чтобы обычное изменение названия вложения
        # не считалось новой загрузкой.
        _check_storage_quota(
            user_id=listing.user_id,
            uploaded_file=attachment.file,
        )
    try:
        attachment.full_clean()
    except FileNotFoundError as error:
        raise ValidationError(_("The file is missing from storage.")) from error

    attachment.save()

    return attachment


@transaction.atomic
def add_listing_file(
    *, actor: User, listing_id: UUID | str, title: str, uploaded_file: File,
) -> ListingFile:
    # Добавить файл в собственное объявление активного пользователя.
    """Upload an attachment to a listing owned by the active requesting user."""
    actor = lock_active_user(user=actor)

    listing = Listing.all_objects.select_for_update().get(
        pk=listing_id,
    )

    if listing.user_id != actor.pk:
        raise PermissionDenied(
            _("You can only upload files to your own listing.")
        )

    attachment = ListingFile(
        listing=listing,
        title=title,
        file=uploaded_file,
    )
    return _save_locked_listing_file(listing=listing, attachment=attachment)


def _check_storage_quota(*, user_id: UUID | str, uploaded_file: File) -> None:
    # Проверить объём файлов аккаунта, включая мягко удалённые.
    """Check account storage usage before accepting new file content.

    Call while the owner's account row is locked so uploads share a consistent
    quota check. Include soft-deleted attachments, but skip files missing from
    storage.

    Raises:
        ValidationError: Existing files plus the upload exceed the account quota.
    """
    used_size = 0

    attachments = ListingFile.all_objects.filter(
        listing__user_id=user_id,
    ).only("file")

    for attachment in attachments.iterator():
        if not attachment.file.name:
            continue

        try:
            used_size += attachment.file.size
        except FileNotFoundError:
            continue

    if used_size + uploaded_file.size > MAX_ACCOUNT_STORAGE:
        raise ValidationError(
            _("The account storage limit has been reached.")
        )


