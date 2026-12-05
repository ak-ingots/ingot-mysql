"""The default database of MySQL."""

__all__ = ("DefaultMysqlDatabase",)

import typing as t

from .base import MysqlDatabase

if t.TYPE_CHECKING:
    from ingot_mysql.project import MysqlProject


class DefaultMysqlDatabase(MysqlDatabase):
    """The database of the configs ``MYSQL_DEFAULT_*``."""

    project: "MysqlProject"

    @t.override
    def _get_host(self) -> str:
        return self.project.settings.configs.MYSQL_DEFAULT_HOST

    @t.override
    def _get_port(self) -> int:
        return self.project.settings.configs.MYSQL_DEFAULT_PORT

    @t.override
    def _get_user(self) -> str:
        return self.project.settings.configs.MYSQL_DEFAULT_USER

    @t.override
    def _get_password(self) -> str:
        return self.project.settings.configs.MYSQL_DEFAULT_PASSWORD

    @t.override
    def _get_database(self) -> str:
        return self.project.settings.configs.MYSQL_DEFAULT_DATABASE

    @t.override
    def _get_timeout(self) -> float:
        return self.project.settings.configs.MYSQL_DEFAULT_TIMEOUT

    @t.override
    def _get_lock_timeout(self) -> int:
        return self.project.settings.configs.MYSQL_DEFAULT_LOCK_TIMEOUT

    @t.override
    def _get_pool_size(self) -> int:
        return self.project.settings.configs.MYSQL_DEFAULT_POOL_SIZE
