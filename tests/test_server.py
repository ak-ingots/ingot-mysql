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
from ingot_sql.sql import Sql, SqlDatabaseError, SqlTransientError
from ingot_sql.testing.contracts import SqlDatabaseContract
from ingots.testing import ProjectFixture, ProjectTestCase

from ingot_mysql import MysqlProject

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

        async def sleep() -> None:
            async with db.transaction() as tx:
                await tx.execute(Sql("SELECT SLEEP(5)"))

        for _ in range(3):  # more than the pool
            task = asyncio.create_task(sleep())
            await asyncio.sleep(0.1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        for _ in range(3):
            async with db.transaction() as tx:
                self.assertEqual(await tx.fetch_one(Sql("SELECT 1")), (1,))

    async def test_a_cancelled_read_leaves_no_connection_broken(self) -> None:
        db = self.db

        async def read() -> None:
            query = Sql("SELECT SLEEP(5)")
            async with db.transaction() as tx, tx.fetch_all(query) as rows:
                async for _ in rows:
                    pass

        task = asyncio.create_task(read())
        await asyncio.sleep(0.1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(Sql("SELECT 1")), (1,))

    async def test_a_cancelled_read_of_a_row_leaves_no_connection_broken(
        self,
    ) -> None:
        db = self.db

        async def read() -> None:
            async with db.transaction() as tx:
                await tx.fetch_one(Sql("SELECT SLEEP(5)"))

        task = asyncio.create_task(read())
        await asyncio.sleep(0.1)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(Sql("SELECT 1")), (1,))

    async def test_the_database_tells_its_server(self) -> None:
        self.assertEqual(
            repr(self.db), f"<DefaultMysqlDatabase 127.0.0.1:{PORT}/ingot>"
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
