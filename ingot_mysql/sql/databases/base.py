"""The base of the databases of MySQL, on mysql-connector-python."""

__all__ = ("MysqlDatabase",)

import abc
import asyncio
import typing as t
from collections.abc import AsyncGenerator

import mysql.connector.aio
from ingot_sql.sql import (
    SqlDatabaseError,
    SqlIntegrityError,
    SqlTransientError,
    Statement,
)
from ingot_sql.sql.databases import BaseSqlDatabase
from mysql.connector import errors
from mysql.connector.aio.abstracts import MySQLConnectionAbstract

Connection: t.TypeAlias = MySQLConnectionAbstract

# a unique key, a column not null, a foreign key both ways, a check
INTEGRITY: t.Final = frozenset({1062, 1048, 1451, 1452, 3819})
# a lock wait, a deadlock, the server out of reach, gone, or the connection
# lost, or closed by the server as idle
TRANSIENT: t.Final = frozenset({1205, 1213, 2003, 2006, 2013, 2055, 4031})


class MysqlDatabase(BaseSqlDatabase[Connection]):
    """
    A database of MySQL on mysql-connector-python, ``mysql.connector.aio``:
    the pool of ingot-sql of its connections, each in autocommit out of a
    transaction, a transaction begun by ``START TRANSACTION``. A lock held
    by another connection is waited for :meth:`_get_lock_timeout` seconds,
    then ``SqlTransientError``.

    It takes its settings from the hooks, which a subclass implements:
    :meth:`_get_host`, :meth:`_get_port`, :meth:`_get_user`,
    :meth:`_get_password`, :meth:`_get_database`, :meth:`_get_timeout`,
    :meth:`_get_lock_timeout` and, of the base, :meth:`_get_pool_size`.
    """

    ROWS_A_BATCH: t.ClassVar[int] = 100

    _broken: set[int]

    @t.override
    def __init__(self) -> None:
        super().__init__()
        self._broken = set()

    @t.override
    def __repr__(self) -> str:
        return (
            f"<{type(self).__qualname__} "
            f"{self._get_host()}:{self._get_port()}/{self._get_database()}>"
        )

    @abc.abstractmethod
    def _get_host(self) -> str:
        """The host of the server."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_host")

    @abc.abstractmethod
    def _get_port(self) -> int:
        """The port of the server."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_port")

    @abc.abstractmethod
    def _get_user(self) -> str:
        """The user to log in as."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_user")

    @abc.abstractmethod
    def _get_password(self) -> str:
        """Its password."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_password")

    @abc.abstractmethod
    def _get_database(self) -> str:
        """The database to use; empty, none."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_database")

    @abc.abstractmethod
    def _get_timeout(self) -> float:
        """The seconds to wait to connect."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_timeout")

    @abc.abstractmethod
    def _get_lock_timeout(self) -> int:
        """The whole seconds to wait for a lock, of a row or of a table."""
        raise NotImplementedError(f"{type(self).__qualname__}._get_lock_timeout")

    @t.override
    def _escape_literal(self, text: str) -> str:
        # mysql-connector replaces every %s of the text, by a regular
        # expression, a quoted one too, and knows no escape for it
        if "%s" in text:
            raise ValueError(
                "a %s of the text, read by mysql-connector as a placeholder"
            )
        return text

    @t.override
    def _get_placeholder(self, number: int) -> str:
        return "%s"

    @t.override
    def _is_reusable(self, connection: Connection) -> bool:
        # a statement cut by a cancellation leaves the protocol in the
        # middle of a reply; the server rolls its transaction back when the
        # connection goes
        if id(connection) in self._broken:
            self._broken.discard(id(connection))
            return False
        return True

    @t.override
    async def _close(self, connection: Connection) -> None:
        await connection.close()

    @t.override
    async def _begin(self, connection: Connection) -> None:
        await connection.start_transaction()

    @t.override
    async def _commit(self, connection: Connection) -> None:
        await connection.commit()

    @t.override
    async def _rollback(self, connection: Connection) -> None:
        if id(connection) not in self._broken:
            await connection.rollback()

    @t.override
    async def _execute(self, connection: Connection, statement: Statement) -> int:
        try:
            async with await connection.cursor() as cursor:
                await cursor.execute(statement.text, statement.values)
                return cursor.rowcount
        except asyncio.CancelledError:
            self._broken.add(id(connection))
            raise

    @t.override
    async def _fetch_all(
        self, connection: Connection, statement: Statement
    ) -> AsyncGenerator[tuple[t.Any, ...]]:
        try:
            # unbuffered: the rows read from the socket a batch at a time;
            # closed early, the cursor reads the rest of them off it
            async with await connection.cursor(buffered=False) as cursor:
                await cursor.execute(statement.text, statement.values)
                while batch := await cursor.fetchmany(self.ROWS_A_BATCH):
                    for row in batch:
                        yield tuple(row)
        except asyncio.CancelledError:
            self._broken.add(id(connection))
            raise

    @t.override
    async def _fetch_one(
        self, connection: Connection, statement: Statement
    ) -> tuple[t.Any, ...] | None:
        try:
            # unbuffered, so that one row is held; the rest is read off the
            # socket when the cursor closes
            async with await connection.cursor(buffered=False) as cursor:
                await cursor.execute(statement.text, statement.values)
                row = await cursor.fetchone()
                return None if row is None else tuple(row)
        except asyncio.CancelledError:
            self._broken.add(id(connection))
            raise

    @t.override
    def _translate_error(self, error: Exception) -> SqlDatabaseError:
        if isinstance(error, OSError):
            # mysql.connector.aio lets a refused or timed out connection out
            # as it is, not as an error of its own
            return SqlTransientError.for_code(f"{type(error).__name__}", "")
        if not isinstance(error, errors.Error):
            return SqlDatabaseError.for_code(f"{type(error).__name__}: {error}", "")
        # an error with no number of MySQL has -1
        code = str(error.errno) if error.errno and error.errno > 0 else ""
        if error.errno in INTEGRITY:
            return SqlIntegrityError.for_code("a constraint refused the change", code)
        if error.errno in TRANSIENT or isinstance(error, errors.InterfaceError):
            return SqlTransientError.for_code("the database is unavailable", code)
        return SqlDatabaseError.for_code("the database refused the statement", code)

    @t.override
    async def _connect(self) -> Connection:
        # without pool arguments, connect gives a connection, not a pooled one
        connection = t.cast(
            Connection,
            await mysql.connector.aio.connect(
                host=self._get_host(),
                port=self._get_port(),
                user=self._get_user(),
                password=self._get_password(),
                database=self._get_database(),
                connection_timeout=self._get_timeout(),
                autocommit=True,
                consume_results=True,
            ),
        )
        lock = self._get_lock_timeout()
        try:
            async with await connection.cursor() as cursor:
                # innodb waits for a lock of a row, lock_wait_timeout for one
                # of a table, a year by default
                await cursor.execute(
                    "SET SESSION innodb_lock_wait_timeout = %s,"
                    " lock_wait_timeout = %s",
                    (lock, lock),
                )
        except BaseException:
            await connection.close()
            raise
        return connection
