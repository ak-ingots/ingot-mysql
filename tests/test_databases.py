"""The database of MySQL without a server: its errors."""

import unittest

from ingot_sql.sql import SqlDatabaseError, SqlIntegrityError, SqlTransientError
from mysql.connector import errors

from ingot_mysql.sql.databases import DefaultMysqlDatabase


def create_database() -> DefaultMysqlDatabase:
    return DefaultMysqlDatabase.__new__(DefaultMysqlDatabase)


class TranslateErrorTestCase(unittest.TestCase):
    def translate(self, error: Exception) -> SqlDatabaseError:
        return create_database()._translate_error(error)

    def test_a_constraint_refused_is_an_integrity_error(self) -> None:
        for errno in (1062, 1048, 1451, 1452, 3819):
            with self.subTest(errno):
                error = self.translate(errors.IntegrityError(errno=errno))
                self.assertIs(type(error), SqlIntegrityError)
                self.assertEqual(error.code, str(errno))

    def test_a_failure_to_retry_is_transient(self) -> None:
        for error in (
            errors.DatabaseError(errno=1205),
            errors.DatabaseError(errno=1213),
            errors.OperationalError(errno=2013),
            errors.InterfaceError(errno=2003),
            errors.InterfaceError("no errno"),
            ConnectionRefusedError(111, "Connect call failed"),
            TimeoutError(),
        ):
            with self.subTest(error):
                self.assertIs(type(self.translate(error)), SqlTransientError)

    def test_the_rest_is_a_database_error(self) -> None:
        for error, code in (
            (errors.ProgrammingError(errno=1146), "1146"),
            (errors.DatabaseError("no errno"), ""),
            (ValueError("not of the driver"), ""),
        ):
            with self.subTest(error):
                translated = self.translate(error)
                self.assertIs(type(translated), SqlDatabaseError)
                self.assertEqual(translated.code, code)
