"""
The queries of MySQL, ``db.queries`` of its database: the marker of the
dialect, its statements, its template and the unit of them, no database needed.
"""

__all__ = ("Mysql", "MysqlQueriesUnit", "MysqlTemplate", "MysqlStatement")

import typing as t

from ingot_sql.sql.queries import BaseSqlQueriesUnit

from .data import Mysql, MysqlStatement
from .template import MysqlTemplate


class MysqlQueriesUnit(BaseSqlQueriesUnit[Mysql]):
    """
    The queries of MySQL, ``db.queries`` of a
    :class:`~ingot_mysql.sql.databases.MysqlDatabase`.
    """

    @t.override
    def create_template(self, text: t.LiteralString) -> MysqlTemplate[t.Any]:
        return MysqlTemplate(text)
