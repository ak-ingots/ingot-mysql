"""The logging unit of the defaults with the logger of the addon."""

__all__ = ("MysqlLoggingUnit",)

import typing as t

from ingots.defaults.logging import LoggingUnit

if t.TYPE_CHECKING:
    from .project import MysqlProject


class MysqlLoggingUnit(LoggingUnit):
    """
    The logging unit, with the logger of the addon, ``ingot_mysql``, at
    ``MYSQL_LOGGING_LEVEL``.
    """

    project: "MysqlProject"

    @t.override
    def build_loggers(self) -> dict[str, dict[str, t.Any]]:
        level = self.project.settings.configs.MYSQL_LOGGING_LEVEL
        addon = {"level": level, "handlers": ["default"], "propagate": False}
        return {**super().build_loggers(), "ingot_mysql": addon}
