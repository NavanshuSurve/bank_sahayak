"""Django runner that refuses the persistent development database."""

from django.core.management import call_command
from django.db import connections
from django.test.runner import DiscoverRunner


class IsolatedDatabaseTestRunner(DiscoverRunner):
    """Run tests only against the pre-provisioned local test database."""

    test_database_name = "bank_sahayak_test"

    def setup_databases(self, **kwargs):
        alias = "default"
        connection = connections[alias]
        configured_name = connection.settings_dict["NAME"]
        if configured_name != self.test_database_name:
            raise RuntimeError(
                "Refusing to run tests outside bank_sahayak_test. "
                f"Configured database: {configured_name}"
            )
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database()")
            actual_name = cursor.fetchone()[0]
        if actual_name != self.test_database_name:
            raise RuntimeError(
                "Database identity check failed before tests: "
                f"{actual_name}"
            )
        call_command(
            "migrate",
            database=alias,
            interactive=False,
            verbosity=0,
        )
        return []

    def teardown_databases(self, old_config, **kwargs):
        connections.close_all()
