"""
ingot-mysql: MySQL for Ingots applications, the backend of ingot-sql on mysql-
connector-python. An application inherits from :class:`MysqlProject`, or joins
the units of the addon, ``settings`` and ``logging``, with those of its other
addons.
"""

__all__ = ("MysqlProject",)

from .project import MysqlProject
