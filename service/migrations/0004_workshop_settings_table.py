from pathlib import Path

from django.db import migrations


def apply_migration_sql(apps, schema_editor):
    """Выполняет SQL-файл миграции через соединение Django."""
    sql_path = Path(__file__).resolve().parents[2] / "sql" / "migration.sql"
    sql = sql_path.read_text(encoding="utf-8")
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(sql)


class Migration(migrations.Migration):
    dependencies = [
        ("service", "0003_car_models_catalog"),
    ]

    operations = [
        migrations.RunPython(
            apply_migration_sql,
            reverse_code=migrations.RunPython.noop,
        ),
    ]
