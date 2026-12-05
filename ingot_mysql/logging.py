"""The logging unit of ingot-sql with the logger of the addon."""

__all__ = ("MysqlLoggingUnit",)

import typing as t

from ingot_sql.logging import SqlLoggingUnit

if t.TYPE_CHECKING:
    from .project import MysqlProject


class MysqlLoggingUnit(SqlLoggingUnit):
    """
    The logging unit of ingot-sql, with the logger of the addon,
    ``ingot_mysql``, at ``MYSQL_LOGGING_LEVEL``.
    """

    project: "MysqlProject"

    @t.override
    def build_loggers(self) -> dict[str, dict[str, t.Any]]:
        level = self.project.settings.configs.MYSQL_LOGGING_LEVEL
        addon = {"level": level, "handlers": ["default"], "propagate": False}
        return {**super().build_loggers(), "ingot_mysql": addon}
