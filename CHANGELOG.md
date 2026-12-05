# ingot-mysql Changelog

ingot-mysql is rewritten from scratch starting with 0.5.0; versions up to 0.4.0 on TestPyPI and 0.1.0 on PyPI
are the previous implementation.

<!-- towncrier release notes start -->

## [0.5.0] - 2026-12-05
### Added
- Started ingot-mysql, an addon of Ingots for MySQL, the backend of ingot-sql,
  for `ingots` 0.39. Its skeleton: `MysqlProject`, the project of the defaults
  with the addon's `MysqlSettingsUnit`, whose `MysqlConfigs` add
  `MYSQL_LOGGING_LEVEL`, and `MysqlLoggingUnit`, which adds the logger
  `ingot_mysql` at that level; `python -m ingot_mysql` runs it on its own. The
  development automation of the ecosystem comes with it: `make check` (lint,
  tests on the working tree and on the built wheel for every supported Python,
  coverage, changelog check), towncrier news fragments, and the `ci` and
  `release` workflows.