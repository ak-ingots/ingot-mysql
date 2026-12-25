"""
The queries of MySQL, ``db.queries`` of its databases: the marks and the names
as the connector reads them, no server, and the lines mypy refuses.
"""

import importlib
import itertools
import typing as t

from ingot_sql.sql import BoundStatement, SqlStatementError, Statement
from ingot_sql.sql.queries import BaseSqlQueriesUnit
from ingots.testing import ProjectFixture, ProjectTestCase

from ingot_mysql import MysqlProject
from ingot_mysql.sql import queries as mysql_queries
from ingot_mysql.sql.databases import MysqlDatabase
from ingot_mysql.sql.queries import Mysql, MysqlQueriesUnit, MysqlStatement

from .names import Name


def prepare_find_age[DialectType](
    queries: BaseSqlQueriesUnit[DialectType],
) -> Statement[DialectType, str]:
    """A statement of an addon, prepared once for any dialect."""
    quote, marks = queries.quote_name, queries.generate_placeholders()
    return Statement(
        f"SELECT {quote(Name('age'))} FROM {quote(Name('users'))}"
        f" WHERE {quote(Name('name'))} = {next(marks)}"
    )


class QueriesTestCase(ProjectTestCase):
    app = ProjectFixture(MysqlProject)

    async def test_the_queries_of_a_database_are_a_unit_of_mysql(self) -> None:
        queries = self.app.sql.databases.default.queries
        self.assertIsInstance(queries, MysqlQueriesUnit)

    async def test_a_value_is_marked_by_the_placeholder_of_the_driver(self) -> None:
        queries = self.app.sql.databases.default.queries
        marks = queries.generate_placeholders()
        self.assertEqual([next(marks) for _ in range(3)], ["%s"] * 3)
        self.assertEqual(
            list(itertools.islice(queries.generate_placeholders(), 500)), ["%s"] * 500
        )

    async def test_a_name_is_quoted_by_backticks_a_backtick_doubled(self) -> None:
        quote = self.app.sql.databases.default.queries.quote_name
        for name, quoted in (
            ("users", "`users`"),
            ("a`b", "`a``b`"),
            ("`", "````"),
            ("x`, 2 -- ", "`x``, 2 -- `"),
            ("a\\", "`a\\`"),
            ('it\'s "q"', '`it\'s "q"`'),
            ("# /* */ ? {} $$", "`# /* */ ? {} $$`"),
        ):
            with self.subTest(name):
                self.assertEqual(quote(Name(name)), quoted)

    async def test_a_percent_of_a_name_passes_as_written(self) -> None:
        quote = self.app.sql.databases.default.queries.quote_name
        for name in ("10%", "%", "%d", "% s", "s%", "%%", "%(a)s"):
            with self.subTest(name):
                self.assertEqual(quote(Name(name)), f"`{name}`")

    async def test_a_placeholder_or_a_nul_in_a_name_is_refused(self) -> None:
        quote = self.app.sql.databases.default.queries.quote_name
        for text in ("%s", "a%sb", "%%s", "a\0b", "\0"):
            with self.subTest(text):
                name = Name(text)
                with self.assertRaises(SqlStatementError) as caught:
                    quote(name)
                self.assertIs(caught.exception.sql, name)

    async def test_an_addon_written_once_gives_a_statement_of_mysql(self) -> None:
        statement = prepare_find_age(self.app.sql.databases.default.queries)
        bound = statement.bind("bee")
        self.assertEqual(
            (bound.text, bound.values),
            ("SELECT `age` FROM `users` WHERE `name` = %s", ("bee",)),
        )

    async def test_the_template_is_gone(self) -> None:
        self.assertFalse(hasattr(mysql_queries, "MysqlTemplate"))
        self.assertFalse(hasattr(MysqlQueriesUnit, "create_template"))
        with self.assertRaises(ModuleNotFoundError):
            importlib.import_module("ingot_mysql.sql.queries.template")


# What mypy refuses, checked by `make lint`: never called. Each `type: ignore`
# is a line that must be an error, else mypy reports the ignore unused.
class Mariadb(Mysql):
    pass


class Postgresql:
    pass


async def check_mypy(
    db: MysqlDatabase,
    named: MysqlStatement[str, int],
    mariadb: BoundStatement[Mariadb],
    postgresql: BoundStatement[Postgresql],
) -> None:
    # the unit of the database is of dialect Mysql, not Any
    t.assert_type(prepare_find_age(db.queries), Statement[Mysql, str])
    t.assert_type(named.bind("bee", 30), BoundStatement[Mysql])
    named.bind(30, 30)  # type: ignore[arg-type]
    named.bind("bee")  # type: ignore[call-arg]
    async with db.transaction() as tx:
        await tx.execute(named.bind("bee", 30))
        row = await tx.fetch_one(named.bind("bee", 30))
        t.assert_type(row, tuple[t.Any, ...] | None)
        tx.fetch_all(named.bind("bee", 30))
        # a dialect of MySQL passes
        await tx.execute(mariadb)
        await tx.fetch_one(mariadb)
        tx.fetch_all(mariadb)

        await tx.execute(postgresql)  # type: ignore[arg-type]
        await tx.fetch_one(postgresql)  # type: ignore[arg-type]
        tx.fetch_all(postgresql)  # type: ignore[arg-type]
        # not bound
        await tx.execute(named)  # type: ignore[arg-type]
        await tx.fetch_one(named)  # type: ignore[arg-type]
        tx.fetch_all(named)  # type: ignore[arg-type]
        # a text
        await tx.execute("DELETE FROM users")  # type: ignore[arg-type]
