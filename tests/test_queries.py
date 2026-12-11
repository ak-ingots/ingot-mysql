"""
The ``BaseSqlTemplate`` of MySQL and the queries of its databases: statements built with
no server, and the lines mypy refuses.
"""

import typing as t
import unittest

from ingot_sql.sql import BaseSqlTemplate, SqlName, SqlStatementError, Statement
from ingot_sql.sql.queries import BaseSqlQueriesUnit
from ingots.puer import Slot
from ingots.testing import ProjectFixture, ProjectTestCase

from ingot_mysql import MysqlProject
from ingot_mysql.sql import MysqlSqlUnit
from ingot_mysql.sql import queries as mysql_queries
from ingot_mysql.sql.databases import (
    DefaultMysqlDatabase,
    MysqlDatabase,
    MysqlSqlDatabasesUnit,
)
from ingot_mysql.sql.queries import (
    Mysql,
    MysqlQueriesUnit,
    MysqlStatement,
    MysqlTemplate,
)

SECRET = "s3cret"


class ReplicaSqlDatabasesUnit(MysqlSqlDatabasesUnit):
    replica = Slot(DefaultMysqlDatabase)


class ReplicaSqlUnit(MysqlSqlUnit):
    databases = Slot(ReplicaSqlDatabasesUnit)


class ReplicaProject(MysqlProject):
    sql = Slot(ReplicaSqlUnit)


def find_age[DialectType](
    queries: BaseSqlQueriesUnit[DialectType], name: str
) -> Statement[DialectType, tuple[int]]:
    """A query of an addon, written once for any dialect."""
    template: BaseSqlTemplate[DialectType, tuple[int]] = queries.create_template(
        "SELECT {} FROM {} WHERE {} = {}"
    )
    return template.build(SqlName("age"), SqlName("users"), SqlName("name"), name)


class MysqlSqlTestCase(unittest.TestCase):
    def test_a_value_is_bound_by_the_placeholder_of_the_driver(self) -> None:
        statement = MysqlTemplate("SELECT {}, {}").build(SECRET, 2)
        self.assertEqual(
            (statement.text, statement.values), ("SELECT %s, %s", (SECRET, 2))
        )
        self.assertNotIn(SECRET, repr(statement))

    def test_a_name_is_quoted_by_backticks_a_backtick_doubled(self) -> None:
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
                statement = MysqlTemplate("SELECT {}").build(SqlName(name))
                self.assertEqual(
                    (statement.text, statement.values), (f"SELECT {quoted}", ())
                )

    def test_a_percent_of_a_name_passes_as_written(self) -> None:
        for name in ("10%", "%", "%d", "% s", "s%", "%%", "%(a)s"):
            with self.subTest(name):
                statement = MysqlTemplate("SELECT {}").build(SqlName(name))
                self.assertEqual(statement.text, f"SELECT `{name}`")

    def test_a_placeholder_of_the_driver_in_a_name_is_refused(self) -> None:
        for name in ("%s", "a%sb", "%%s"):
            with self.subTest(name):
                template = MysqlTemplate("SELECT {}, {}")
                with self.assertRaises(SqlStatementError) as caught:
                    template.build(SECRET, SqlName(name))
                self.assertIs(caught.exception.sql, template)
                self.assertNotIn(SECRET, str(caught.exception))
                self.assertNotIn(SECRET, repr(caught.exception))

    def test_a_nul_in_a_name_is_refused(self) -> None:
        with self.assertRaises(SqlStatementError):
            MysqlTemplate("SELECT {}").build(SqlName("a\0b"))

    def test_what_mysql_reads_beyond_the_base_is_refused(self) -> None:
        for text in (
            "SELECT 1 # a comment",
            "SELECT 5 % 2",
            "SELECT %s",
            "SELECT {} %",
            "SELECT '{}'",
            'SELECT "{}"',
            "SELECT `a`",
            "SELECT $$a$$",
            "SELECT 1 -- {}",
            "SELECT /* {} */ 1",
            "SELECT 1\0",
            "SELECT {a}",
            "SELECT {{}}",
            "SELECT }",
            "SELECT {}1",
        ):
            with self.subTest(text):
                with self.assertRaises(SqlStatementError):
                    MysqlTemplate(text)

    def test_what_only_other_drivers_read_passes(self) -> None:
        text = "SELECT @a, @@version, ?, a:b, [1]"
        self.assertEqual(MysqlTemplate(text).build().text, text)

    def test_the_values_of_fragments_are_in_order(self) -> None:
        adult = MysqlTemplate("age >= {}").build(18)
        named = MysqlTemplate("{} AND name <> {}").build(adult, "bee")
        statement = MysqlTemplate("SELECT {} FROM {} WHERE {} LIMIT {}").build(
            "a", SqlName("users"), named, 10
        )
        self.assertEqual(
            statement.text,
            "SELECT %s FROM `users` WHERE   age >= %s  AND name <> %s  LIMIT %s",
        )
        self.assertEqual(statement.values, ("a", 18, "bee", 10))

    def test_params_not_matching_the_placeholders_are_refused(self) -> None:
        with self.assertRaises(SqlStatementError):
            MysqlTemplate("SELECT {}").build()


class QueriesTestCase(ProjectTestCase):
    app = ProjectFixture(ReplicaProject)

    async def test_the_queries_of_a_database_give_the_template_of_mysql(self) -> None:
        queries = self.app.sql.databases.default.queries
        self.assertIsInstance(queries, MysqlQueriesUnit)
        self.assertIsInstance(queries.create_template("SELECT {}"), MysqlTemplate)
        with self.assertRaises(SqlStatementError):
            queries.create_template("SELECT 5 % 2")

    async def test_each_database_has_its_own_queries(self) -> None:
        databases = self.app.sql.databases
        self.assertIsNot(databases.default.queries, databases.replica.queries)
        self.assertIsNot(
            databases.default.queries.create_template("SELECT 1"),
            databases.replica.queries.create_template("SELECT 1"),
        )

    async def test_an_addon_written_once_gives_a_statement_of_mysql(self) -> None:
        statement = find_age(self.app.sql.databases.default.queries, "bee")
        self.assertEqual(
            (statement.text, statement.values),
            ("SELECT `age` FROM `users` WHERE `name` = %s", ("bee",)),
        )

    async def test_the_dialect_is_public_from_the_queries(self) -> None:
        for name in ("Mysql", "MysqlQueriesUnit", "MysqlTemplate", "MysqlStatement"):
            with self.subTest(name):
                self.assertIn(name, mysql_queries.__all__)


# What mypy refuses, checked by `make lint`: never called. Each `type: ignore`
# is a line that must be an error, else mypy reports the ignore unused.
class Mariadb(Mysql):
    pass


class Other:
    pass


class OtherTemplate[RowType = tuple[t.Any, ...]](BaseSqlTemplate[Other, RowType]):
    pass


async def check_runners(
    db: MysqlDatabase,
    project: MysqlProject,
    mariadb: Statement[Mariadb],
    named: MysqlStatement[tuple[str]],
    other: Statement[Other, tuple[str]],
) -> None:
    async with db.transaction() as tx:
        await tx.execute(named)
        await tx.execute(mariadb)
        await tx.execute(MysqlTemplate("SELECT 1").build())
        row = await tx.fetch_one(named)
        if row is not None:
            t.assert_type(row, tuple[str])
        await tx.execute(other)  # type: ignore[arg-type]
        await tx.fetch_one(other)  # type: ignore[arg-type]
        tx.fetch_all(other)  # type: ignore[arg-type]
        await tx.execute(MysqlTemplate("DELETE FROM users"))  # type: ignore[arg-type]
        await tx.execute("DELETE FROM users")  # type: ignore[arg-type]
    async with project.sql.databases.default.transaction() as tx:
        await tx.execute(other)  # type: ignore[arg-type]


def take_mariadb(statement: Statement[Mariadb]) -> None:
    pass


def check_fragments(db: MysqlDatabase, mariadb: Statement[Mariadb]) -> None:
    built = MysqlTemplate[tuple[str]]("SELECT name FROM users").build()
    t.assert_type(built, MysqlStatement[tuple[str]])
    take_mariadb(built)  # type: ignore[arg-type]
    where = MysqlTemplate("SELECT 1 WHERE {}")
    where.build(mariadb)
    where.build(OtherTemplate("a = 1").build())  # type: ignore[arg-type]
    where.build(MysqlTemplate("a = 1"))  # type: ignore[arg-type]
    own = db.queries.create_template("SELECT 1 WHERE {}")
    own.build(OtherTemplate("a = 1").build())  # type: ignore[arg-type]
    OtherTemplate("SELECT 1 WHERE {}").build(built)  # type: ignore[arg-type]
