# ingot-mysql Changelog

ingot-mysql is rewritten from scratch starting with 0.5.0; versions up to 0.4.0 on TestPyPI and 0.1.0 on PyPI
are the previous implementation.

<!-- towncrier release notes start -->

## [0.9.0] - 2026-12-25
### Added
- Added the bootstrap `ingot-mysql/project`, a project on MySQL: its settings, logging and SQL units, the project, an entry point and a test, flat or as a package.

### Changed
- On ingots 0.41 and ingot-sql 0.15.

## [0.8.0] - 2026-12-24
### Changed
- On ingots 0.40 and ingot-sql 0.14.

## [0.7.0] - 2026-12-11
### Changed
- **Breaking:** moved to the statements of `ingot-sql` 0.13: the database no
  longer compiles a template (`db.compile` is gone), the runners take a
  `MysqlStatement`, built by `MysqlTemplate` or by `db.queries.create_template(text)`
  of `ingot_mysql.sql.queries`. A template holding a `#`, a `%`, a quote or a
  comment is refused: a literal goes as a value, a name as `SqlName`.

## [0.6.0] - 2026-12-05
### Added
- The database of MySQL on the base of ingot-sql: `MysqlProject` on
  `SqlProject`, its `sql.databases.default` a `DefaultMysqlDatabase` of the
  configs `MYSQL_DEFAULT_*`, on mysql-connector-python; a lock waited for
  `MYSQL_DEFAULT_LOCK_TIMEOUT`; the errors of MySQL by their number as those of
  ingot-sql; a connection a cancellation left in the middle of a reply
  replaced. The contract of ingot-sql passed against MySQL 8.4.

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