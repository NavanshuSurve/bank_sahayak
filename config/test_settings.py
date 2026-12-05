"""Safe settings for the isolated PostgreSQL test database."""

import os

from .settings import *  # noqa: F401,F403


TEST_DATABASE_NAME = os.getenv("TEST_DB_NAME", "bank_sahayak_test")
DATABASES["default"]["NAME"] = TEST_DATABASE_NAME
DATABASES["default"]["USER"] = os.getenv("TEST_DB_USER", DATABASES["default"]["USER"])
DATABASES["default"]["PASSWORD"] = os.getenv("TEST_DB_PASSWORD", DATABASES["default"]["PASSWORD"])
TEST_RUNNER = "config.test_runner.IsolatedDatabaseTestRunner"
ALLOW_PUBLIC_REGISTRATION = False
ENABLE_LEGACY_AI = False
REQUIRE_INTERNAL_SERVICE_AUTH = True
BANK_SAHAYAK_SERVICE_KEY = "test-only-bank-sahayak-service-key"
