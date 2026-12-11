"""The template of a statement of MySQL, :class:`MysqlTemplate`."""

__all__ = ("MysqlTemplate",)

import typing as t

from ingot_sql.sql import BaseSqlTemplate, SqlStatementError

from .data import Mysql


class MysqlTemplate[RowType = tuple[t.Any, ...]](BaseSqlTemplate[Mysql, RowType]):
    """
    A template of MySQL, its placeholder ``%s`` of mysql-connector; it refuses
    a ``#`` and a ``%`` too. A name holding ``%s`` is refused when built.

    The text of a template is code of its author alone: data of outside goes
    as params, names as ``SqlName``, never by an f-string. Test each new
    template on a real database.
    """

    FORBIDDEN = (*BaseSqlTemplate.FORBIDDEN, "#", "%")

    @t.override
    def _get_placeholder(self) -> str:
        return "%s"

    @t.override
    def _quote_name(self, name: str) -> str:
        # mysql-connector replaces every %s of the text, by a regular
        # expression, a quoted one too, and unescapes no %%
        if "%s" in name:
            raise SqlStatementError.for_statement("a %s in a name", self)
        return "`" + name.replace("`", "``") + "`"
