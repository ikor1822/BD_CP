
from pathlib import Path

from django.conf import settings
from django.db import connections
from django.test.runner import DiscoverRunner


class PostgreSQLSchemaTestRunner(DiscoverRunner):
    def setup_databases(self, **kwargs):
        connection = connections["default"]
        test_db_name = connection.creation._get_test_db_name()

        # Создаём чистую тестовую базу.
        connection.close()
        connection.creation._create_test_db(
            verbosity=self.verbosity,
            autoclobber=True,
            keepdb=False,
        )

        # Временно подключаемся к тестовой базе.
        original_name = connection.settings_dict["NAME"]
        connection.close()
        connection.settings_dict["NAME"] = test_db_name

        try:
            # Тестовая БД получает ту же структуру, функции, триггеры и
            # представления, что и обычная БД приложения. Демоданные из seed.sql
            # не загружаются: каждый тест создаёт собственные изолированные данные.
            sql_files = (
                "schema.sql",
                "functions_and_procedures.sql",
                "audit_and_triggers.sql",
                "views_and_matview.sql",
            )
            with connection.cursor() as cursor:
                for filename in sql_files:
                    sql_path = settings.BASE_DIR / "sql" / filename
                    sql = sql_path.read_text(encoding="utf-8-sig")
                    cursor.execute(sql)
        finally:
            connection.close()
            connection.settings_dict["NAME"] = original_name

        original_keepdb = self.keepdb
        self.keepdb = True

        try:
            return super().setup_databases(**kwargs)
        finally:
            self.keepdb = original_keepdb
