"""
The database against a real MySQL: run by ``make integration`` and
``make coverage``, which start the server of ``docker-compose.yml`` and set
``INGOT_MYSQL_TEST_PORT``; skipped without it.
"""

import asyncio
import contextlib
import os
import pathlib
import re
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
SLEEP: t.Final = BoundStatement[Mysql](text="SELECT SLEEP(10)")
ONE: t.Final = BoundStatement[Mysql](text="SELECT 1")
# too many rows to be read off in time
ENDLESS: t.Final = BoundStatement[Mysql](
    text="WITH RECURSIVE n (i) AS"
    " (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 1000)"
    " SELECT REPEAT('x', 2000) FROM n AS a, n AS b, n AS c"
)
README = pathlib.Path(__file__).parent.parent / "README.md"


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
            # a lock waited for longer than configured fails, not hangs
            async with asyncio.timeout(5):
                yield
        finally:
            await other.close()

    async def test_a_lock_is_waited_for_as_configured(self) -> None:
        # of a row, then of a table
        query = BoundStatement[Mysql](
            text="SELECT @@innodb_lock_wait_timeout, @@lock_wait_timeout"
        )
        async with self.db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(query), (1, 1))

    async def test_the_pool_has_the_connections_of_its_config(self) -> None:
        async with asyncio.timeout(5), self.db.transaction(), self.db.transaction():
            with self.assertRaises(TimeoutError):
                async with asyncio.timeout(0.1), self.db.transaction():
                    pass

    async def test_a_cancelled_statement_leaves_no_connection_broken(self) -> None:
        for run in ("execute", "fetch_one", "fetch_all"):
            with self.subTest(run), self.assertNoLogs("ingot_sql", "WARNING"):

                async def sleep() -> None:
                    async with self.db.transaction() as tx:
                        if run == "fetch_all":
                            async with tx.fetch_all(SLEEP) as rows:
                                await anext(rows)
                        else:
                            await getattr(tx, run)(SLEEP)

                task = asyncio.create_task(sleep())
                await asyncio.sleep(0.1)
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 5)
                # both connections of the pool
                async with (
                    asyncio.timeout(5),
                    self.db.transaction() as one,
                    self.db.transaction() as two,
                ):
                    self.assertEqual(await one.fetch_one(ONE), (1,))
                    self.assertEqual(await two.fetch_one(ONE), (1,))

    async def test_a_transaction_cancelled_at_any_step_breaks_no_connection(
        self,
    ) -> None:
        async def run() -> None:
            async with self.db.transaction() as tx:
                await tx.fetch_one(ONE)

        # BEGIN and COMMIT are too short to be cut by a time: by the steps of
        # the loop instead, past the last one of a transaction
        for steps in range(1, 60):
            with self.subTest(steps):
                task = asyncio.create_task(run())
                for _ in range(steps):
                    await asyncio.sleep(0)
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await asyncio.wait_for(task, 5)
                # both connections of the pool
                async with (
                    asyncio.timeout(5),
                    self.db.transaction() as one,
                    self.db.transaction() as two,
                ):
                    self.assertEqual(await one.fetch_one(ONE), (1,))
                    self.assertEqual(await two.fetch_one(ONE), (1,))

    async def test_a_read_cancelled_ends_at_once(self) -> None:
        for name in ("within the rows", "within the rest read off"):
            for delay in (0.1, 0.11, 0.12):  # wherever in a packet it comes
                with (
                    self.subTest(name, delay=delay),
                    self.assertNoLogs("ingot_sql", "WARNING"),
                ):
                    task = asyncio.create_task(self._read(name == "within the rows"))
                    await asyncio.sleep(delay)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await asyncio.wait_for(task, 5)

    async def test_a_block_takes_no_statement_after_one_cancelled(self) -> None:
        theirs = BoundStatement[Mysql](text="SELECT SLEEP(0.05), 'theirs'")
        with self.assertRaises(SqlTransientError):
            async with self.db.transaction() as tx:
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(0.02):
                        await tx.fetch_one(theirs)
                await asyncio.sleep(0.1)  # its reply has come meanwhile
                await tx.fetch_one(ONE)

    async def test_a_connection_is_kept_after_an_answer(self) -> None:
        numbers = BoundStatement[Mysql](text="SELECT 1 UNION ALL SELECT 2")
        kept: set[int] = set()
        async with self.db.transaction():  # one connection of the two is left
            for _ in range(2):
                with self.assertRaises(SqlDatabaseError):
                    async with self.db.transaction() as tx:
                        kept.add(tx.connection.connection_id)
                        await tx.execute(BoundStatement(text="SELECT * FROM missing"))
                async with self.db.transaction() as tx:
                    kept.add(tx.connection.connection_id)
                    async with tx.fetch_all(numbers) as rows:
                        await anext(rows)
        self.assertEqual(len(kept), 1)

    async def test_a_connection_closed_by_the_server_is_replaced(self) -> None:
        # told by its error, no failure of the rollback to log
        with (
            self.assertNoLogs("ingot_sql", "WARNING"),
            self.assertRaises(SqlTransientError),
        ):
            async with self.db.transaction() as one, self.db.transaction() as two:
                await two.execute(
                    BoundStatement(text=f"KILL {one.connection.connection_id}")
                )
                await one.fetch_one(ONE)
        async with (
            asyncio.timeout(5),
            self.db.transaction() as one,
            self.db.transaction() as two,
        ):
            self.assertEqual(await one.fetch_one(ONE), (1,))
            self.assertEqual(await two.fetch_one(ONE), (1,))

    async def _read(self, is_whole: bool) -> None:
        async with self.db.transaction() as tx, tx.fetch_all(ENDLESS) as rows:
            async for _ in rows:
                if not is_whole:
                    break


@unittest.skipUnless(PORT, "no MySQL: run make integration")
class StatementsTestCase(ProjectTestCase):
    """What the README tells of the statements of MySQL."""

    server = ProjectFixture(MysqlProject, configs=CONFIGS)

    async def test_the_values_of_each_type_come_back(self) -> None:
        db = await self.server.sql.databases.default
        # what the connector escapes itself, beside what the contract sends
        values = ("\\' \n\0\x1a é\U0001f600", b"\xff\0'\\%s", 1.5, -(2**63), None)
        query = BoundStatement[Mysql](text="SELECT %s, %s, %s, %s, %s", values=values)
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(query), values)

    async def test_a_percent_of_a_text_is_written_once_a_format_is_a_value(
        self,
    ) -> None:
        db = await self.server.sql.databases.default
        bare = BoundStatement[Mysql](text="SELECT 7 % 4, 'a%b', '%%'")
        valued = Statement[Mysql, str, str](
            "SELECT 7 % 4, 'a%b', TIME_FORMAT('10:11:12', %s), 'abc' LIKE %s"
        ).bind("%H:%i:%s", "a%")
        async with db.transaction() as tx:
            self.assertEqual(await tx.fetch_one(bare), (3, "a%b", "%%"))
            self.assertEqual(await tx.fetch_one(valued), (3, "a%b", "10:11:12", 1))

    async def test_the_example_of_the_readme_runs(self) -> None:
        db = await self.server.sql.databases.default
        example = re.search(
            r"^```python\n(from ingot_mysql\.sql\.databases .*?)^```$",
            README.read_text(),
            re.M | re.S,
        )
        assert example is not None
        names: dict[str, t.Any] = {}
        exec(example[1], names)
        drop = BoundStatement[Mysql](text="DROP TABLE IF EXISTS users")
        create = BoundStatement[Mysql](
            text="CREATE TABLE users (name VARCHAR(100) PRIMARY KEY, age INT)"
        )
        async with db.transaction() as tx:
            await tx.execute(drop)
            await tx.execute(create)
        self.assertTrue(await names["add_user"](db, "o'bee", 30))
        self.assertFalse(await names["add_user"](db, "o'bee", 31))
        async with db.transaction() as tx:
            await tx.execute(drop)


@unittest.skipUnless(PORT, "no MySQL: run make integration")
class LifecycleTestCase(ProjectTestCase):
    server = ProjectFixture(MysqlProject, configs=CONFIGS)

    async def test_a_start_that_cannot_connect_is_refused(self) -> None:
        for changed, kind, code in (
            ({"MYSQL_DEFAULT_PASSWORD": "wrong"}, SqlDatabaseError, "1045"),
            ({"MYSQL_DEFAULT_PORT": "1"}, SqlTransientError, ""),
        ):
            with self.subTest(changed):
                project = await ProjectFixture(
                    MysqlProject, configs={**CONFIGS, **changed}
                ).create(self)
                with self.assertRaises(SqlDatabaseError) as caught:
                    await project.sql.databases.default
                self.assertIs(type(caught.exception), kind)
                self.assertEqual(caught.exception.code, code)

    async def test_the_shutdown_closes_the_connections(self) -> None:
        db = await self.server.sql.databases.default
        async with db.transaction() as tx:
            pass
        await db._shut_down()
        self.assertFalse(tx.connection.is_socket_connected())
