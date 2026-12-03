"""Создание служебной группы сотрудников независимо от демонстрационных данных."""

from django.db import migrations


def create_staff_group(apps, schema_editor):
    """Создать Staff, сохранив существующую группу и её настройки."""
    Group = apps.get_model("auth", "Group")
    Group.objects.using(schema_editor.connection.alias).get_or_create(name="Staff")


class Migration(migrations.Migration):
    dependencies = [
        ("users", "0003_user_restore_requires_superuser"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(
            create_staff_group,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
