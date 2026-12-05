import contextlib
import io
import os
import typing as t
import unittest
from unittest import mock

from ingot_sql.project import SqlProject
from ingots.defaults.cli import CommandRunner

import ingot_mysql
from ingot_mysql.__main__ import main
from ingot_mysql.logging import MysqlLoggingUnit
from ingot_mysql.settings import MysqlConfigs, MysqlSettingsUnit
from ingot_mysql.sql import MysqlSqlUnit
from ingot_mysql.sql.databases import DefaultMysqlDatabase, MysqlSqlDatabasesUnit


class ProjectTestCase(unittest.TestCase):
    @t.override
    def setUp(self) -> None:
        self.enterContext(mock.patch.dict(os.environ, clear=True))
        # the logging is not under test: keep the handlers of the test run
        self.enterContext(mock.patch("logging.config.dictConfig"))

    def run_project(self, *argv: str) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = CommandRunner(
                ingot_mysql.MysqlProject, ["--config", "IS_PRINT_CONFIGS=off", *argv]
            ).run()
        return code, out.getvalue()

    def test_the_project_extends_that_of_ingot_sql(self) -> None:
        project = ingot_mysql.MysqlProject
        self.assertTrue(issubclass(project, SqlProject))
        self.assertIs(project.settings.cls, MysqlSettingsUnit)
        self.assertIs(project.logging.cls, MysqlLoggingUnit)
        self.assertIs(MysqlSettingsUnit.configs.cls, MysqlConfigs)
        self.assertIs(project.sql.cls, MysqlSqlUnit)
        self.assertIs(MysqlSqlUnit.databases.cls, MysqlSqlDatabasesUnit)
        self.assertIs(MysqlSqlDatabasesUnit.default.cls, DefaultMysqlDatabase)

    def test_the_configs_of_the_addon_are_read(self) -> None:
        os.environ["INGOT_MYSQL_LOGGING_LEVEL"] = "debug"
        code, out = self.run_project("settings", "list")
        self.assertEqual(code, 0)
        self.assertIn("MYSQL_LOGGING_LEVEL = DEBUG\n", out)

    def test_the_logging_has_the_logger_of_the_addon(self) -> None:
        code, out = self.run_project(
            "--config", "MYSQL_LOGGING_LEVEL=warning", "logging", "info"
        )
        self.assertEqual(code, 0)
        self.assertIn("        ingot_mysql:\n            level: 30\n", out)

    def test_the_addon_runs_on_its_own(self) -> None:
        os.environ["INGOT_IS_PRINT_CONFIGS"] = "off"
        with (
            mock.patch("sys.argv", ["ingot_mysql", "logging", "info"]),
            contextlib.redirect_stdout(io.StringIO()) as out,
            self.assertRaises(SystemExit) as exit,
        ):
            main()
        self.assertEqual(exit.exception.code, 0)
        self.assertIn("ingot_mysql:", out.getvalue())
