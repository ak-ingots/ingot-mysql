"""
The database against a real MySQL: run by ``make integration`` and
``make coverage``, which start the server of ``docker-compose.yml`` and set
``INGOT_MYSQL_TEST_PORT``; skipped without it.
"""

import asyncio
import contextlib
import os
import typing as t
import unittest
from collections.abc import AsyncIterator

import mysql.connector.aio
from ingot_sql.project import SqlProject
from ingot_sql.sql import (
    BoundStatement,
    SqlDatabaseError,
    SqlTransientError,
    Statement,
)
from ingot_sql.testing.contracts import SqlDatabaseContract
from ingots.testing import ProjectFixture, ProjectTestCase

from ingot_mysql import MysqlProject
from ingot_mysql.sql.queries import Mysql

from .names import Name

PORT = os.environ.get("INGOT_MYSQL_TEST_PORT", "")
CONFIGS: t.Final = {
    "MYSQL_DEFAULT_HOST": "127.0.0.1",
    "MYSQL_DEFAULT_PORT": PORT,
    "MYSQL_DEFAULT_USER": "ingot",
    "MYSQL_DEFAULT_PASSWORD": "p@ss:w/rd",
    "MYSQL_DEFAULT_DATABASE": "ingot",
    "MYSQL_DEFAULT_LOCK_TIMEOUT": "1",
    "MYSQL_DEFAULT_POOL_SIZE": "2",
}
SLEEP: t.Final = BoundStatement[Mysql](text="SELECT SLEEP(5)")
ONE: t.Final = BoundStatement[Mysql](text="SELECT 1")


@unittest.skipUnless(PORT, "no MySQL: run make integration")
class MysqlDatabaseTestCase(SqlDatabaseContract, ProjectTestCase):
    server = ProjectFixture(MysqlProject, configs=CONFIGS)

    @t.override
    async def create_project(self) -> SqlProject:
        return self.server

    @t.override
    @contextlib.asynccontextmanager
    async def hold_lock(self) -> AsyncIterator[None]:
        other = await mysql.connector.aio.connect(
            host="127.0.0.1",
            port=int(PORT),
            user="ingot",
            password="p@ss:w/rd",
            database="ingot",
        )
        try:
            async with await other.cursor() as cursor:
                await cursor.execute("LOCK TABLES ingot_sql_contract WRITE")
            yield
            async with await other.cursor() as cursor:
                await cursor.execute("UNLOCK TABLES")
        finally:
            await other.close()

    async def test_a_cancelled_statement_leaves_no_connection_broken(self) -> None:
        db = self.db

        async def sleep() -> None:
            async with db.transaction() as tx:
                await tx.execute(SLEEP)

        for _ in range(3):  # more than the pool
            task = asyncio.create_task(sleep())
            await asyncio.sleep(0.1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        for _ in range(3):
            async with db.transaction() as tx:
                self.assertEqual(await tx.fetch_one(ONE), (1,))

    async def test_a_cancelled_read_leaves_no_connection_broken(self) -> None:
        db = self.db

        async def read() -> None:
            async with db.transaction() as tx, tx.fetch_all(SLEEP) as rows:
                async for _ in rows:
                    pass

        task = asyncio.create_task(read())
        await asyncio.sleep(0.1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(ONE), (1,))

    async def test_a_cancelled_read_of_a_row_leaves_no_connection_broken(
        self,
    ) -> None:
        db = self.db

        async def read() -> None:
            async with db.transaction() as tx:
                await tx.fetch_one(SLEEP)

        task = asyncio.create_task(read())
        await asyncio.sleep(0.1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(ONE), (1,))

    async def test_the_database_tells_its_server(self) -> None:
        self.assertEqual(
            repr(self.db), f"<DefaultMysqlDatabase 127.0.0.1:{PORT}/ingot>"
        )


@unittest.skipUnless(PORT, "no MySQL: run make integration")
class StatementServerTestCase(ProjectTestCase):
    """What the server reads of a statement written for the connector."""

    server = ProjectFixture(MysqlProject, configs=CONFIGS)

    async def test_a_hostile_value_comes_back_as_it_was_sent(self) -> None:
        db = await self.server.sql.databases.default
        for value in (
            "' OR 1=1 -- ",
            '" OR 1=1 # ',
            "\\'; DROP TABLE t; --",
            "\\",
            "\\'",
            "\n \r \t",
            "\x00 \x1a",
            "*/ /*! 2 */",
            "`",
            "%s %s %",
            "é € \U0001f600",
            "",
            b"\xff\x00'\\%s",
            None,
            -(2**63),
        ):
            with self.subTest(value=value):
                bound = BoundStatement[Mysql](
                    text="SELECT %s, %s", values=(value, "after")
                )
                async with db.transaction() as tx:
                    self.assertEqual(await tx.fetch_one(bound), (value, "after"))

    async def test_a_hostile_name_is_the_one_name_on_the_server(self) -> None:
        db = await self.server.sql.databases.default
        quote = db.queries.quote_name
        for text in (
            'a"b',
            "a'b",
            "a`b",
            "`",
            "x`, 2 --",
            "a\\",
            "10% %d",
            "%%",
            "%(a)s",
            "a?b",
            "{} {x}",
            "a # b",
            "a -- b",
            "a /* b */ c",
            "a;b $$",
            "é € b",
        ):
            with self.subTest(text):
                name = Name(text)
                drop = BoundStatement[t.Any](text=f"DROP TABLE IF EXISTS {quote(name)}")
                async with db.transaction() as tx:
                    await tx.execute(drop)
                    await tx.execute(
                        BoundStatement(
                            text=f"CREATE TABLE {quote(name)} ({quote(name)} TEXT)"
                        )
                    )
                    try:
                        await tx.execute(
                            BoundStatement(
                                text=f"INSERT INTO {quote(name)} ({quote(name)})"
                                " VALUES (%s)",
                                values=("v",),
                            )
                        )
                        async with await tx.connection.cursor() as cursor:
                            await cursor.execute(
                                f"SELECT {quote(name)} FROM {quote(name)}"
                            )
                            self.assertEqual(await cursor.fetchall(), [("v",)])
                            # the name as the server tells it, not as the same
                            # quoting reads it back
                            self.assertEqual(cursor.column_names, (text,))
                            await cursor.execute(
                                "SELECT table_name FROM information_schema.tables"
                                " WHERE table_schema = DATABASE()"
                            )
                            tables = [str(row[0]) for row in await cursor.fetchall()]
                            self.assertIn(text, tables)
                    finally:
                        await tx.execute(drop)

    async def test_a_literal_percent_is_written_once(self) -> None:
        db = await self.server.sql.databases.default
        text = "SELECT 7 % 4, 'a%b', '%%'"
        like = Statement[Mysql, str](f"{text}, 'abc' LIKE %s").bind("a%")
        plain = Statement[Mysql](text).bind()
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(like), (3, "a%b", "%%", 1))
            self.assertEqual(await tx.fetch_one(plain), (3, "a%b", "%%"))

    async def test_a_format_holding_a_mark_is_a_value(self) -> None:
        db = await self.server.sql.databases.default
        formatted = Statement[Mysql, str, str]("SELECT TIME_FORMAT('10:11:12', %s), %s")
        async with db.transaction() as tx:
            self.assertEqual(
                await tx.fetch_one(formatted.bind("%H:%i:%s", "bee")),
                ("10:11:12", "bee"),
            )

    async def test_a_value_refused_by_the_server_is_not_in_the_error(self) -> None:
        db = await self.server.sql.databases.default
        create = BoundStatement[Mysql](text="CREATE TEMPORARY TABLE leak (n INT)")
        insert = Statement[Mysql, str]("INSERT INTO leak VALUES (%s)").bind("s3cret")
        with self.assertRaises(SqlDatabaseError) as caught:
            async with db.transaction() as tx:
                await tx.execute(create)
                await tx.execute(insert)
        # the server tells it, in the cause alone
        self.assertIn("s3cret", str(caught.exception.__cause__))
        self.assertNotIn("s3cret", repr(caught.exception))

    async def test_a_value_the_driver_cannot_bind_is_a_database_error(self) -> None:
        db = await self.server.sql.databases.default
        with self.assertRaises(SqlDatabaseError):
            async with db.transaction() as tx:
                await tx.execute(
                    BoundStatement[Mysql](text="SELECT %s", values=(object(),))
                )


@unittest.skipUnless(PORT, "no MySQL: run make integration")
class ServerTestCase(ProjectTestCase):
    wrong = ProjectFixture(
        MysqlProject, configs={**CONFIGS, "MYSQL_DEFAULT_PASSWORD": "wrong"}
    )
    closed = ProjectFixture(
        MysqlProject, configs={**CONFIGS, "MYSQL_DEFAULT_PORT": "1"}
    )

    async def test_a_password_refused_fails_the_start(self) -> None:
        with self.assertRaises(SqlDatabaseError) as caught:
            await self.wrong.sql.databases.default
        self.assertEqual(caught.exception.code, "1045")

    async def test_a_server_out_of_reach_fails_the_start_as_transient(self) -> None:
        with self.assertRaises(SqlTransientError) as caught:
            await self.closed.sql.databases.default
        self.assertIsInstance(caught.exception.__cause__, ConnectionRefusedError)
