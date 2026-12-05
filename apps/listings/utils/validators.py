# Валидаторы адресных кодов и вложений, а также построение пути загрузки.
"""Validate address codes and uploaded images and build attachment storage paths."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PIL import Image, UnidentifiedImageError

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, RegexValidator
from django.utils.translation import gettext_lazy as _
from pathlib import Path
import re

from ..utils.variables import (ALLOWED_EXTENSIONS,  MAX_FILE_SIZE, MAX_IMAGE_PIXELS, MAX_IMAGE_SIDE,)

if TYPE_CHECKING:
    from django.core.files.base import File

    from apps.listings.models import ListingFile

# Допустимые расширения файлов

validate_file_extension = FileExtensionValidator(
    allowed_extensions=ALLOWED_EXTENSIONS,
)

state_code_validator = RegexValidator(
        regex=r"^[0-9]{2}$",
        message=_("Federal state code must contain exactly 2 digits."),
    )

ags_validator = RegexValidator(
    regex=r"^[0-9]{8}$",
    message=_("AGS must contain exactly 8 digits."),
)

# Максимальный размер файла — 5 МиБ
def validate_file_size(file: File) -> None:
    # Вызвать ValidationError для файла размером больше 5 МиБ.
    """Reject files that exceed the configured upload-size limit."""

    if file.size > MAX_FILE_SIZE:
        raise ValidationError(
            _("File size must not exceed 5 MB.")
        )


def validate_plz(value: str) -> None:
    # Проверить, что почтовый индекс состоит ровно из пяти цифр.
    """Require a postal code containing exactly five ASCII digits."""
    if not re.fullmatch(r"[0-9]{5}", value):
        raise ValidationError(_("PLZ must contain exactly 5 digits."))


def listing_file_upload_to(instance: ListingFile, filename: str) -> str:
    # Вернуть путь к файлу по UUID владельца, объявления и вложения.
    #
    # Расширение берётся из filename и переводится в нижний регистр.
    """Build a UUID-based attachment path while preserving a lowercase file extension."""
    extension = Path(filename).suffix.lower()
    return (
        f"users/{instance.listing.user_id}/"
        f"listings/{instance.listing_id}/"
        f"{instance.pk}{extension}"
    )


def validate_image_content(file: File) -> None:
    # Проверить формат, размеры и целостность изображения.
    """Validate an image's actual content and reset its file position.

    Check that its format matches the extension, dimensions stay within the
    configured limits, and it is not animated. Verify the file structure, then
    reopen and decode it to detect damaged image data. File-size validation is
    handled separately by validate_file_size.

    Args:
        file: A seekable uploaded or stored file.

    Raises:
        ValidationError: The image is damaged, unsupported, or outside the limits.
    """
    formats = {
        ".jpg": "JPEG",
        ".jpeg": "JPEG",
        ".png": "PNG",
        ".webp": "WEBP",
    }

    try:
        file.open("rb")
        file.seek(0)

        with Image.open(file) as image:
            expected_format = formats.get(Path(file.name).suffix.lower())

            if image.format != expected_format:
                raise ValidationError(
                    _("The image format does not match its extension.")
                )

            width, height = image.size

            if (
                width * height > MAX_IMAGE_PIXELS
                or max(width, height) > MAX_IMAGE_SIDE
            ):
                raise ValidationError(
                    _("The image dimensions are too large.")
                )

            if getattr(image, "is_animated", False):
                raise ValidationError(
                    _("Animated images are not supported.")
                )

            image.verify()

        # Повторное открытие нужно после verify().
        file.open("rb")
        file.seek(0)

        with Image.open(file) as image:
            image.load()

    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
    ) as error:
        raise ValidationError(
            _("Upload a valid, undamaged image.")
        ) from error

    finally:
        if not file.closed:
            file.seek(0)
