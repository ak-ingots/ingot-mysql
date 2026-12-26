"""The queries of MySQL, no server, and what mypy takes and refuses."""

import itertools
import typing as t

from ingot_sql.sql import BoundStatement, SqlStatementError, Statement
from ingot_sql.sql.queries import BaseSqlQueriesUnit
from ingots.testing import ProjectFixture, ProjectTestCase
from mysql.connector.aio.abstracts import MySQLConnectionAbstract

from ingot_mysql import MysqlProject
from ingot_mysql.sql.queries import Mysql, MysqlStatement

from .names import Name


class QueriesTestCase(ProjectTestCase):
    app = ProjectFixture(MysqlProject)

    async def test_the_marks_have_no_end(self) -> None:
        marks = self.app.sql.databases.default.queries.generate_placeholders()
        self.assertEqual(list(itertools.islice(marks, 1000)), ["%s"] * 1000)

    async def test_a_name_is_quoted_by_backticks_a_backtick_doubled(self) -> None:
        quote = self.app.sql.databases.default.queries.quote_name
        self.assertEqual(quote(Name('a`b"10% \\')), '`a``b"10% \\`')

    async def test_a_name_the_driver_cannot_carry_is_refused(self) -> None:
        quote = self.app.sql.databases.default.queries.quote_name
        for text in ("a%sb", "a\0b"):
            with self.subTest(text):
                name = Name(text)
                with self.assertRaises(SqlStatementError) as caught:
                    quote(name)
                self.assertIs(caught.exception.sql, name)


# What mypy takes and refuses, checked by `make lint`: never called. Each
# `type: ignore` is a line that must be an error, else mypy reports the ignore
# unused.
async def check_types(project: MysqlProject, named: MysqlStatement[str]) -> None:
    db = project.sql.databases.default
    bound = named.bind("bee")
    # the alias is the statement of the dialect of MySQL, its database's too
    t.assert_type(bound, BoundStatement[Mysql])
    t.assert_type(get_mark(db.queries), Statement[Mysql])
    async with db.transaction() as tx:
        t.assert_type(tx.connection, MySQLConnectionAbstract)
        await tx.execute(bound)
        await tx.execute(BoundStatement[int](text=""))  # type: ignore[arg-type]


def get_mark[DialectType](
    queries: BaseSqlQueriesUnit[DialectType],
) -> Statement[DialectType]:
    """The author of an addon: a statement of whatever dialect it is given."""
    return Statement(next(queries.generate_placeholders()))
