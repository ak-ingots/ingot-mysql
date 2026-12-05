"""The SQL unit of ingot-sql with the databases of MySQL."""

__all__ = ("MysqlSqlUnit",)

from ingot_sql.sql import SqlUnit
from ingots.puer import Slot

from .databases import MysqlSqlDatabasesUnit


class MysqlSqlUnit(SqlUnit):
    databases = Slot(MysqlSqlDatabasesUnit)
