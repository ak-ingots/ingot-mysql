"""The database of MySQL without a server: its configs, its errors."""

import asyncio
import unittest
from unittest import mock

from ingot_sql.sql import SqlDatabaseError, SqlIntegrityError, SqlTransientError
from ingots.testing import ProjectFixture, ProjectTestCase
from mysql.connector import errors

from ingot_mysql import MysqlProject
from ingot_mysql.sql.databases import DefaultMysqlDatabase
from ingot_mysql.sql.databases.base import is_answer

HOST = "127.0.0.1"
SECRET = "s3cret"
CONNECTION = "ingot_mysql.sql.databases.base.MySQLConnection"


class ConnectTestCase(ProjectTestCase):
    app = ProjectFixture(
        MysqlProject,
        configs={
            "MYSQL_DEFAULT_HOST": "db.example",
            "MYSQL_DEFAULT_PORT": "3307",
            "MYSQL_DEFAULT_USER": "bee",
            "MYSQL_DEFAULT_PASSWORD": SECRET,
            "MYSQL_DEFAULT_DATABASE": "shop",
            "MYSQL_DEFAULT_TIMEOUT": "2.5",
        },
    )

    async def test_the_driver_is_given_the_configs(self) -> None:
        db = self.app.sql.databases.default
        with mock.patch(CONNECTION) as connect:
            connect.return_value = mock.AsyncMock()
            await db._connect()
        expected = {
            "host": "db.example",
            "port": 3307,
            "user": "bee",
            "password": SECRET,
            "database": "shop",
            "connection_timeout": 2.5,
        }
        given = connect.call_args.kwargs
        self.assertEqual({name: given[name] for name in expected}, expected)
        self.assertEqual(repr(db), "<DefaultMysqlDatabase db.example:3307/shop>")

    async def test_a_connection_failing_to_be_set_up_is_closed(self) -> None:
        for error in (errors.OperationalError(errno=2013), asyncio.CancelledError()):
            with (
                self.subTest(error),
                mock.patch(CONNECTION) as connect,
            ):
                connect.return_value = mock.AsyncMock()
                connect.return_value.cursor.side_effect = error
                with self.assertRaises(type(error)):
                    await self.app.sql.databases.default._connect()
                connect.return_value.shutdown.assert_awaited_once_with()

    async def test_a_server_that_does_not_answer_is_given_up_in_time(self) -> None:
        # it accepts the connection, then says nothing
        held: list[tuple[asyncio.StreamReader, asyncio.StreamWriter]] = []
        server = await asyncio.start_server(lambda *streams: held.append(streams), HOST)
        project = await ProjectFixture(
            MysqlProject,
            configs={
                "MYSQL_DEFAULT_HOST": HOST,
                "MYSQL_DEFAULT_PORT": str(server.sockets[0].getsockname()[1]),
                "MYSQL_DEFAULT_TIMEOUT": "0.1",
            },
        ).create(self)
        try:
            with self.assertRaises(SqlTransientError):
                async with asyncio.timeout(5):
                    await project.sql.databases.default
            # and hung up
            ((reader, _),) = held
            async with asyncio.timeout(5):
                await reader.read()
        finally:
            server.close()
            for _, writer in held:
                writer.close()


class IsAnswerTestCase(unittest.TestCase):
    def test_a_connection_is_kept_after_an_answer_that_does_not_close_it(self) -> None:
        for expected, numbers in (
            (True, (1062, 1146, 1205, 1213, 3024)),
            (False, (1053, 1153, 1161, 3169, 4031)),  # sent as it closes
            (False, (2006, 2013, 2055, -1)),  # of the connector
        ):
            for errno in numbers:
                with self.subTest(errno):
                    error = errors.DatabaseError(SECRET, errno=errno)
                    self.assertIs(is_answer(error), expected)
        for other in (asyncio.CancelledError(), OSError(), ValueError()):
            with self.subTest(other):
                self.assertIs(is_answer(other), False)


class TranslateErrorTestCase(unittest.TestCase):
    def translate(self, error: Exception) -> SqlDatabaseError:
        return DefaultMysqlDatabase.__new__(DefaultMysqlDatabase)._translate_error(
            error
        )

    def test_an_error_of_the_server_is_told_by_its_number(self) -> None:
        for kind, numbers in (
            (SqlIntegrityError, (1062, 1048, 1451, 1452, 3819)),
            (
                SqlTransientError,
                (1053, 1158, 1161, 1205, 1213, 2003, 2006, 2013, 2055, 3169, 4031),
            ),
            (SqlDatabaseError, (1045, 1146)),
        ):
            for errno in numbers:
                with self.subTest(errno):
                    translated = self.translate(
                        errors.DatabaseError(SECRET, errno=errno)
                    )
                    self.assertIs(type(translated), kind)
                    self.assertEqual(translated.code, str(errno))
                    # the text of the server may show a value: in the cause alone
                    self.assertNotIn(SECRET, repr(translated))

    def test_an_error_with_no_number_is_told_by_its_class(self) -> None:
        for error, kind in (
            (errors.InterfaceError("the connection is lost"), SqlTransientError),
            (ConnectionRefusedError(111, "refused"), SqlTransientError),
            (TimeoutError(), SqlTransientError),
            (errors.ProgrammingError("not bound"), SqlDatabaseError),
            (ValueError("not of the driver"), SqlDatabaseError),
        ):
            with self.subTest(error):
                translated = self.translate(error)
                self.assertIs(type(translated), kind)
                self.assertEqual(translated.code, "")
