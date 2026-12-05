"""
The settings of the addon: its configs, named ``MYSQL_*``, and the settings
unit of the defaults with them.
"""

__all__ = ("MysqlConfigs", "MysqlSettingsUnit")

import logging

from ingots.defaults.settings import SettingsUnit
from ingots.defaults.settings.configs import Configs, LogLevelConfig
from ingots.puer import Slot


class MysqlConfigs(Configs):
    """
    The configs of the defaults with those of MySQL.
    """

    MYSQL_LOGGING_LEVEL = LogLevelConfig(logging.INFO)


class MysqlSettingsUnit(SettingsUnit):
    """The settings unit, with the addon's :class:`MysqlConfigs`."""

    configs = Slot(MysqlConfigs)
