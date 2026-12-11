"""The dialect of MySQL: its marker and its statements."""

__all__ = ("Mysql", "MysqlStatement")

# pyflakes misses a name used in the default of a type parameter alone
import typing as t  # noqa: F401

from ingot_sql.sql import Statement


class Mysql:
    """The marker of the dialect of MySQL, for mypy alone."""


type MysqlStatement[RowType = tuple[t.Any, ...]] = Statement[Mysql, RowType]
