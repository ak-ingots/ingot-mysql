"""The databases of MySQL, each a component of ingot-sql."""

__all__ = ("DefaultMysqlDatabase", "MysqlDatabase", "MysqlSqlDatabasesUnit")

from ingot_sql.sql.databases import SqlDatabasesUnit
from ingots.puer import Slot

from .base import MysqlDatabase
from .default import DefaultMysqlDatabase


class MysqlSqlDatabasesUnit(SqlDatabasesUnit):
    """
    The databases, the default one of MySQL. An application with more
    databases adds them in a subclass, each a subclass of
    :class:`MysqlDatabase` with configs of its own.
    """

    default = Slot(DefaultMysqlDatabase)
