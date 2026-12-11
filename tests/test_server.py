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
    SqlDatabaseError,
    SqlName,
    SqlTransientError,
    Statement,
)
from ingot_sql.testing.contracts import SqlDatabaseContract
from ingots.testing import ProjectFixture, ProjectTestCase

from ingot_mysql import MysqlProject
from ingot_mysql.sql.queries import MysqlTemplate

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

        query = MysqlTemplate("SELECT SLEEP(5)").build()
        one = MysqlTemplate("SELECT 1").build()

        async def sleep() -> None:
            async with db.transaction() as tx:
                await tx.execute(query)

        for _ in range(3):  # more than the pool
            task = asyncio.create_task(sleep())
            await asyncio.sleep(0.1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        for _ in range(3):
            async with db.transaction() as tx:
                self.assertEqual(await tx.fetch_one(one), (1,))

    async def test_a_cancelled_read_leaves_no_connection_broken(self) -> None:
        db = self.db

        query = MysqlTemplate("SELECT SLEEP(5)").build()
        one = MysqlTemplate("SELECT 1").build()

        async def read() -> None:
            async with db.transaction() as tx, tx.fetch_all(query) as rows:
                async for _ in rows:
                    pass

        task = asyncio.create_task(read())
        await asyncio.sleep(0.1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(one), (1,))

    async def test_a_cancelled_read_of_a_row_leaves_no_connection_broken(
        self,
    ) -> None:
        db = self.db

        query = MysqlTemplate("SELECT SLEEP(5)").build()
        one = MysqlTemplate("SELECT 1").build()

        async def read() -> None:
            async with db.transaction() as tx:
                await tx.fetch_one(query)

        task = asyncio.create_task(read())
        await asyncio.sleep(0.1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(one), (1,))

    async def test_the_database_tells_its_server(self) -> None:
        self.assertEqual(
            repr(self.db), f"<DefaultMysqlDatabase 127.0.0.1:{PORT}/ingot>"
        )


@unittest.skipUnless(PORT, "no MySQL: run make integration")
class StatementServerTestCase(ProjectTestCase):
    """The server reads a statement built as its template tells."""

    server = ProjectFixture(MysqlProject, configs=CONFIGS)

    async def fetch(self, statement: Statement[t.Any]) -> tuple[t.Any, ...] | None:
        db = await self.server.sql.databases.default
        async with db.transaction() as tx:
            return await tx.fetch_one(statement)

    async def test_a_hostile_value_comes_back_as_it_was_sent(self) -> None:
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
            "{} {{",
            "? :a @a $$",
            "é € \U0001f600",
            "",
            b"\xff\x00'\\%s",
            None,
            -(2**63),
        ):
            with self.subTest(value=value):
                statement = MysqlTemplate("SELECT {}, {}").build(value, "after")
                self.assertEqual(await self.fetch(statement), (value, "after"))

    async def test_a_hostile_name_goes_round_trip(self) -> None:
        db = await self.server.sql.databases.default
        for name in (
            'a"b',
            "a'b",
            "a`b",
            "`",
            "x`, 2 --",
            "a\\",
            "10% %d",
            "a?b",
            "{} {x}",
            "a # b",
            "a -- b",
            "a /* b */ c",
            "a;b $$",
            "é € b",
        ):
            with self.subTest(name):
                table, column = SqlName(name), SqlName(name)
                drop = MysqlTemplate("DROP TABLE IF EXISTS {}").build(table)
                create = MysqlTemplate("CREATE TABLE {} ({} TEXT)").build(table, column)
                insert = MysqlTemplate("INSERT INTO {} ({}) VALUES ({})").build(
                    table, column, "v"
                )
                select = MysqlTemplate("SELECT {} FROM {}").build(column, table)
                async with db.transaction() as tx:
                    await tx.execute(drop)
                    await tx.execute(create)
                    try:
                        await tx.execute(insert)
                        async with await tx.connection.cursor() as cursor:
                            await cursor.execute(select.text, select.values)
                            self.assertEqual(await cursor.fetchall(), [("v",)])
                            self.assertEqual(cursor.column_names, (name,))
                    finally:
                        await tx.execute(drop)

    async def test_the_values_of_a_fragment_are_in_order(self) -> None:
        difference = MysqlTemplate("{} - {}").build(10, 3)
        statement = MysqlTemplate("SELECT {}, {}, {}").build(1, difference, "z")
        self.assertEqual(await self.fetch(statement), (1, 7, "z"))

    async def test_a_statement_written_by_hand_runs(self) -> None:
        statement: Statement[t.Any] = Statement("SELECT %s", ("bee",))
        self.assertEqual(await self.fetch(statement), ("bee",))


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
