"""The base of the databases of MySQL, on mysql-connector-python."""

__all__ = ("MysqlDatabase",)

import abc
import asyncio
import contextlib
import typing as t
from collections.abc import AsyncGenerator, AsyncIterator, Iterator

from ingot_sql.sql import (
    BoundStatement,
    SqlDatabaseError,
    SqlIntegrityError,
    SqlTransientError,
)
from ingot_sql.sql.databases import BaseSqlDatabase
from ingots.puer import Slot
from mysql.connector import errors
from mysql.connector.aio import MySQLConnection
from mysql.connector.aio.abstracts import (
    MySQLConnectionAbstract,
    MySQLCursorAbstract,
)

from ..queries import Mysql, MysqlQueriesUnit

Connection: t.TypeAlias = MySQLConnectionAbstract
Cursor: t.TypeAlias = MySQLCursorAbstract

# a unique key, a column not null, a foreign key both ways, a check
INTEGRITY: t.Final = frozenset({1062, 1048, 1451, 1452, 3819})
# a lock wait, a deadlock, the server out of reach, gone or shutting down, or
# the connection lost, killed, failing, or closed by the server as idle
TRANSIENT: t.Final = frozenset(
    {1053, *range(1158, 1162), 1205, 1213, 2003, 2006, 2013, 2055, 3169, 4031}
)
# the errors the server sends as it closes the connection: its shutdown, a
# failure of the network or a packet too large, a KILL, its idle timeout
CLOSING: t.Final = frozenset({1053, *range(1152, 1162), 3169, 4031})


class MysqlDatabase(BaseSqlDatabase[Connection, Mysql]):
    """
    A database of MySQL on mysql-connector-python, ``mysql.connector.aio``:
    the pool of ingot-sql of its connections, each in autocommit out of a
    transaction, a transaction begun by ``START TRANSACTION``. A lock held
    by another connection is waited for :meth:`_get_lock_timeout` seconds,
    then ``SqlTransientError``. Its ``queries``, a
    :class:`~ingot_mysql.sql.queries.MysqlQueriesUnit`, give the marks and the
    names of MySQL.

    It takes its settings from the hooks, which a subclass implements:
    :meth:`_get_host`, :meth:`_get_port`, :meth:`_get_user`,
    :meth:`_get_password`, :meth:`_get_database`, :meth:`_get_timeout`,
    :meth:`_get_lock_timeout` and, of the base, :meth:`_get_pool_size`.
    """

    ROWS_A_BATCH: t.ClassVar[int] = 100

    queries = Slot(MysqlQueriesUnit)

    _broken: set[int]
    # by the id of a connection, the error that rolled its transaction back
    _undone: dict[int, errors.Error]

    @t.override
    def __init__(self) -> None:
        super().__init__()
        self._broken = set()
        self._undone = {}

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
    def _is_reusable(self, connection: Connection) -> bool:
        return id(connection) not in self._broken

    @contextlib.contextmanager
    def _breaking(self, connection: Connection) -> Iterator[None]:
        """
        A command that ends by no answer of the server, lost or cut by a
        cancellation in the middle of a reply, breaks its connection. A broken
        one takes no other: it would read the reply of the one before.
        """
        if id(connection) in self._broken:
            raise errors.OperationalError(errno=2013)
        if id(connection) in self._undone:
            # it would be written alone, out of the transaction
            raise self._undone[id(connection)]
        try:
            yield
        except GeneratorExit:  # rows left unread: the cursor has read them off
            raise
        except BaseException as error:
            if not is_answer(error):
                self._broken.add(id(connection))
            raise

    @contextlib.asynccontextmanager
    async def _open_cursor(self, connection: Connection) -> AsyncIterator[Cursor]:
        # unbuffered: the rows are read from the socket as asked for, the rest
        # of them read off it when the cursor closes
        with self._breaking(connection):
            cursor = await connection.cursor(buffered=False)
            # none after a DDL, which commits what came before it
            was_open = connection.in_transaction
            try:
                try:
                    with self._breaking(connection):
                        yield cursor
                finally:
                    # in the middle of a reply, to read on fails, and its error
                    # would hide the cancellation
                    if id(connection) not in self._broken:
                        # a CALL has more replies than its rows, close() reads one
                        while await cursor.nextset():
                            pass
                        await cursor.close()
            except errors.Error as error:
                if was_open:
                    await self._check_transaction(connection, error)
                raise

    async def _check_transaction(
        self, connection: Connection, error: errors.Error
    ) -> None:
        """
        Whether the error of a statement rolled its whole transaction back, as
        a deadlock does: a COMMIT would then succeed with nothing to commit.
        """
        # an error tells no state of the transaction, the answer to a ping does
        with contextlib.suppress(errors.Error, OSError), self._breaking(connection):
            await connection.ping()
            if not connection.in_transaction:
                self._undone[id(connection)] = error

    @t.override
    async def _close(self, connection: Connection) -> None:
        # close() reads the rest of a reply first, of a server that may say
        # nothing more; the server rolls the transaction back when it goes
        if id(connection) in self._broken:
            self._broken.discard(id(connection))
            await connection.shutdown()
        else:
            await connection.close()

    @t.override
    async def _begin(self, connection: Connection) -> None:
        with self._breaking(connection):
            await connection.start_transaction()

    @t.override
    async def _commit(self, connection: Connection) -> None:
        with self._breaking(connection):
            await connection.commit()

    @t.override
    async def _rollback(self, connection: Connection) -> None:
        self._undone.pop(id(connection), None)
        if id(connection) not in self._broken:
            with self._breaking(connection):
                await connection.rollback()

    @t.override
    async def _execute(
        self, connection: Connection, statement: BoundStatement[Mysql]
    ) -> int:
        async with self._open_cursor(connection) as cursor:
            await cursor.execute(statement.text, statement.values)
            return cursor.rowcount

    @t.override
    async def _fetch_all(
        self, connection: Connection, statement: BoundStatement[Mysql]
    ) -> AsyncGenerator[tuple[t.Any, ...]]:
        async with self._open_cursor(connection) as cursor:
            await cursor.execute(statement.text, statement.values)
            while batch := await cursor.fetchmany(self.ROWS_A_BATCH):
                for row in batch:
                    yield tuple(row)

    @t.override
    async def _fetch_one(
        self, connection: Connection, statement: BoundStatement[Mysql]
    ) -> tuple[t.Any, ...] | None:
        async with self._open_cursor(connection) as cursor:
            await cursor.execute(statement.text, statement.values)
            row = await cursor.fetchone()
            return None if row is None else tuple(row)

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
        timeout = self._get_timeout()
        connection = MySQLConnection(
            host=self._get_host(),
            port=self._get_port(),
            user=self._get_user(),
            password=self._get_password(),
            database=self._get_database(),
            connection_timeout=t.cast(int, timeout),  # any seconds do
            autocommit=True,
            consume_results=True,
        )
        lock = self._get_lock_timeout()
        try:
            # connection_timeout is that of the socket alone: a server may take
            # the connection, then say nothing
            async with asyncio.timeout(timeout):
                await connection.connect()
                async with await connection.cursor() as cursor:
                    # innodb waits for a lock of a row, lock_wait_timeout for
                    # one of a table, a year by default
                    await cursor.execute(
                        "SET SESSION innodb_lock_wait_timeout = %s,"
                        " lock_wait_timeout = %s",
                        (lock, lock),
                    )
        except BaseException:
            await connection.shutdown()
            raise
        return connection


def is_answer(error: BaseException) -> bool:
    """
    Internal: whether an error is an answer of the server, its connection
    good for another command. The connector numbers its own errors -1 and from
    2000 to 2999.
    """
    if not isinstance(error, errors.Error) or error.errno in CLOSING:
        return False
    return error.errno >= 1000 and not 2000 <= error.errno < 3000
