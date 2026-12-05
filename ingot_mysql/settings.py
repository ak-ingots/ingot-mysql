"""
The settings of the addon: its configs, named ``MYSQL_*``, and the settings
unit of ingot-sql with them.
"""

__all__ = ("MysqlConfigs", "MysqlSettingsUnit")

import logging

from ingot_sql.settings import SqlConfigs, SqlSettingsUnit
from ingots.defaults.settings.configs import (
    FloatConfig,
    IntConfig,
    LogLevelConfig,
    SecureStrConfig,
    StrConfig,
)
from ingots.puer import Slot


class MysqlConfigs(SqlConfigs):
    """
    The configs of ingot-sql with those of MySQL. ``MYSQL_DEFAULT_*`` are
    those of the default database: another takes configs of its own,
    ``MYSQL_<NAME>_*``.
    """

    MYSQL_LOGGING_LEVEL = LogLevelConfig(logging.INFO)

    MYSQL_DEFAULT_HOST = StrConfig("localhost")
    MYSQL_DEFAULT_PORT = IntConfig(3306)
    MYSQL_DEFAULT_USER = StrConfig("root")
    MYSQL_DEFAULT_PASSWORD = SecureStrConfig("")
    MYSQL_DEFAULT_DATABASE = StrConfig("")
    MYSQL_DEFAULT_TIMEOUT = FloatConfig(10.0)
    MYSQL_DEFAULT_LOCK_TIMEOUT = IntConfig(50)
    MYSQL_DEFAULT_POOL_SIZE = IntConfig(5)


class MysqlSettingsUnit(SqlSettingsUnit):
    """The settings unit, with the addon's :class:`MysqlConfigs`."""

    configs = Slot(MysqlConfigs)
