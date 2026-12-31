# ingot-mysql Changelog

ingot-mysql is rewritten from scratch starting with 0.5.0; versions up to 0.4.0 on TestPyPI and 0.1.0 on PyPI
are the previous implementation.

<!-- towncrier release notes start -->

## [0.11.0] - 2026-12-31
### Changed
- Moved on to ingots 0.43 and ingot-sql 0.18.

### Fixed
- A `CALL` of a procedure that selects is read to its last reply: the statements after it read the reply of the one before, and what they wrote could be lost in silence.
- A transaction whose block caught a deadlock raises its `SqlTransientError` again, by the next statement and at the commit: MySQL rolled it back in silence.

## [0.10.0] - 2026-12-26
### Changed
- **Breaking:** on ingot-sql 0.17, whose statements it takes ([changelog](https://github.com/ak-ingots/ingot-sql/blob/main/CHANGELOG.md)): a text made once and bound to the values of each call.

    - `MysqlTemplate` and `db.queries.create_template` are gone, with no alias: write the text, `%s` for a value, then `Statement(text).bind(...)`. Code of any backend takes `db.queries.generate_placeholders()` and `db.queries.quote_name(name)`.
    - Nothing reads a text now, where a template refused quotes and `%`. Never put a mark in quotes, `'%s'`: it is an injection. No literal `%s` beside values, bind the format.
    - The type arguments of `MysqlStatement` were the row and are now the values: mypy does not tell an old annotation left as it was.
    - `Mysql` and `MysqlStatement` are imported from `ingot_mysql.sql.queries`; its module `data` is gone.
- Moved on to ingots 0.42.

### Fixed
- A `fetch_all` cancelled in the middle of its rows raised `SqlDatabaseError` in place of
  the cancellation, or waited for the rest of them. It now ends at once.
- A connection closed by the server, by a restart, a `KILL` or as idle, went back to the
  pool, and so did one whose `BEGIN`, `COMMIT` or `ROLLBACK` was cancelled in the middle of
  a reply. Both are now replaced. A block that caught a
  timeout of a statement and went on read the reply of that one for the next: it is now
  refused, `SqlTransientError`. The errors 1053 and 3169, of a server shutting down and of
  a `KILL`, are `SqlTransientError`.
- `MYSQL_DEFAULT_TIMEOUT` bounds the whole opening of a connection: a server that took it,
  then said nothing, was waited for without end.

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