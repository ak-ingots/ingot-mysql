"""
The dialect of MySQL: its marker, its statements and the unit of its queries.
"""

__all__ = ("Mysql", "MysqlQueriesUnit", "MysqlStatement")

import itertools
import typing as t
from collections.abc import Iterator

from ingot_sql.sql import Statement
from ingot_sql.sql.queries import BaseSqlQueriesUnit


class Mysql:
    """The marker of the dialect of MySQL, for mypy alone."""


type MysqlStatement[*ValuesType] = Statement[Mysql, *ValuesType]


class MysqlQueriesUnit(BaseSqlQueriesUnit[Mysql]):
    """
    The queries of MySQL, ``db.queries`` of a
    :class:`~ingot_mysql.sql.databases.MysqlDatabase`: the mark ``%s``, a name
    in backticks.

    A mark is never put in quotes. mysql-connector puts a value into the text
    itself, in quotes if it is a string, so a mark written in quotes lets the
    value out of them, an injection::

        WHERE name = %s       -- right
        WHERE name = '%s'     -- wrong

    A pattern of ``LIKE`` is a value too, ``LIKE %s``. A literal ``%`` of a
    text is written once; a literal ``%s``, as of a format of time, is taken
    for a mark, in quotes too, and nothing escapes it: bind it as a value.
    """

    # mysql-connector replaces every %s of the text, a quoted name too, and
    # unescapes no %%: a name holding one cannot be carried
    FORBIDDEN_IN_NAMES: t.ClassVar[tuple[str, ...]] = (
        *BaseSqlQueriesUnit.FORBIDDEN_IN_NAMES,
        "%s",
    )

    @t.override
    def _generate_placeholders(self) -> Iterator[str]:
        return itertools.repeat("%s")

    @t.override
    def _quote_name(self, name: str) -> str:
        return "`" + name.replace("`", "``") + "`"
