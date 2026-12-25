"""A project on MySQL: the settings, the logging, the SQL unit and the project
of an application or a package, over `ingots/project`."""

__all__ = ("DESCRIPTION", "INCLUDES", "NEXT_STEPS", "Params")

from py_bootstrap import params

DESCRIPTION = (
    "A project on MySQL: its settings, logging and SQL units, the project, "
    "an entry point and a test; with no name, a flat application"
)

INCLUDES = ["ingots/project"]

NEXT_STEPS = """
The project needs `ingot-mysql`, which brings `ingot-sql` and the driver.

The default database reads `MYSQL_DEFAULT_HOST`, `MYSQL_DEFAULT_PORT`,
`MYSQL_DEFAULT_USER`, `MYSQL_DEFAULT_PASSWORD` and `MYSQL_DEFAULT_DATABASE`,
with the prefix of the project (`APP_` of a flat application; a package
inherits the one of the project it extends, `INGOT_` by default), also from
`--configs-file` or `--config`; `@RUN_COMMAND@ settings list` shows them with
the rest.

The code takes the database from the project, `await
self.project.sql.databases.default`. Another database is a subclass of
`MysqlDatabase` with configs of its own, a slot of
`@CLASS_NAME@SqlDatabasesUnit`.
"""


class Params(params.Params):
    """Everything comes from `ingots/project`."""
