"""The project of the addon: what an application on MySQL inherits from."""

__all__ = ("MysqlProject",)

from ingot_sql.project import SqlProject
from ingots.puer import Slot

from .logging import MysqlLoggingUnit
from .settings import MysqlSettingsUnit
from .sql import MysqlSqlUnit


class MysqlProject(SqlProject):
    """
    The project of ingot-sql with MySQL bound: :class:`MysqlSettingsUnit`,
    :class:`MysqlLoggingUnit` and :class:`MysqlSqlUnit`, its
    ``sql.databases.default`` a ``DefaultMysqlDatabase``. An application
    inherits from it and sets its own ``env_configs_prefix``; the addon run
    on its own (``python -m ingot_mysql``) keeps the prefix of the
    defaults, ``INGOT``.
    """

    settings = Slot(MysqlSettingsUnit)
    logging = Slot(MysqlLoggingUnit)
    sql = Slot(MysqlSqlUnit)
