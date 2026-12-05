"""The project of the addon: what an application inherits from."""

__all__ = ("MysqlProject",)

from ingots.defaults import Project
from ingots.puer import Slot

from .logging import MysqlLoggingUnit
from .settings import MysqlSettingsUnit


class MysqlProject(Project):
    """
    The project of the defaults with the addon's :class:`MysqlSettingsUnit` and
    :class:`MysqlLoggingUnit`. An application inherits from it and sets its own
    ``env_configs_prefix``; the addon run on its own (``python -m ingot_mysql``)
    keeps the prefix of the defaults, ``INGOT``.
    """

    settings = Slot(MysqlSettingsUnit)
    logging = Slot(MysqlLoggingUnit)
