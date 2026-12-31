# ingot-mysql

[![PyPI](https://img.shields.io/pypi/v/ingot-mysql.svg)](https://pypi.org/project/ingot-mysql/)
[![Python](https://img.shields.io/pypi/pyversions/ingot-mysql.svg)](https://pypi.org/project/ingot-mysql/)
[![ci](https://github.com/ak-ingots/ingot-mysql/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ak-ingots/ingot-mysql/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](https://github.com/ak-ingots/ingot-mysql/blob/main/LICENSE)

<!-- Links must be absolute: this README also renders on PyPI. -->

MySQL for Ingots applications: the backend of
[ingot-sql](https://github.com/ak-ingots/ingot-sql) on mysql-connector-python,
the official driver of MySQL. An application writes against ingot-sql, its
transactions, statements and errors, and binds MySQL once. An addon of
[Ingots](https://github.com/ak-ingots/ingots).

**Status:** pre-alpha. The database of MySQL, its pool, the queries unit of its
statements, and the contract of ingot-sql passed against MySQL 8.4.

## For Consumers

### Install

```sh
uv add ingot-mysql
```

### Integrate

An application of Ingots has its own configs, settings, logging and project;
each takes the class of the addon among its bases:

```python
# app/project.py
import typing as t

from ingot_mysql import MysqlProject
from ingot_mysql.logging import MysqlLoggingUnit
from ingot_mysql.settings import MysqlConfigs, MysqlSettingsUnit
from ingots.puer import Slot


class AppConfigs(MysqlConfigs):
    pass


class AppSettingsUnit(MysqlSettingsUnit):
    configs = Slot(AppConfigs)


class AppLoggingUnit(MysqlLoggingUnit):
    project: "AppProject"


class AppProject(MysqlProject):
    env_configs_prefix = "APP"
    settings = Slot(AppSettingsUnit)
    logging = Slot(AppLoggingUnit)
```

`MysqlProject` is the `SqlProject` of ingot-sql with MySQL bound: its
`sql.databases.default` is a `DefaultMysqlDatabase` of the configs
`MYSQL_DEFAULT_*`. The application runs through its own `__main__.py`:

```python
# app/__main__.py
import sys

from ingots.defaults.cli import CommandRunner
from ingots.defaults.logging import configure_startup_logging

from .project import AppProject

configure_startup_logging()
sys.exit(CommandRunner(AppProject).run())
```

```sh
uv run python -m app settings list    # the configs, MYSQL_* among them
uv run python -m app logging info     # the loggers, ingot_mysql among them
```

### Use

The statements, the transactions, the rows and the errors are those of
ingot-sql, [its README](https://github.com/ak-ingots/ingot-sql#readme) tells
them. A statement is a text made once, `Statement`, then bound to the values of
each call and run by a transaction. Code of MySQL alone writes the text as
mysql-connector takes it:

```python
from ingot_mysql.sql.databases import MysqlDatabase
from ingot_mysql.sql.queries import MysqlStatement
from ingot_sql.sql import SqlIntegrityError, Statement

ADD_USER: MysqlStatement[str, int] = Statement(
    "INSERT INTO users (name, age) VALUES (%s, %s)"
)


async def add_user(db: MysqlDatabase, name: str, age: int) -> bool:
    try:
        async with db.transaction() as tx:
            await tx.execute(ADD_USER.bind(name, age))
    except SqlIntegrityError:
        return False  # the name is taken
    return True
```

mypy refuses a statement of another dialect, one not bound, and values of
another type or number. The error is caught around the block of the
transaction, never within it. Code written once for any backend takes the
marks and the names from the database, `db.queries.generate_placeholders()`
and `db.queries.quote_name(name)`.

What is of MySQL:

- The mark of a value is `%s`. A literal `%` of a text is written once, `%`, but
  no literal `%s` stands beside values: mysql-connector takes it for a mark,
  within quotes too, and `%%s` does not escape it. Bind the format as a value,
  or write `%S` for the seconds of a time.
- A name is quoted by backticks, a backtick of it doubled, by
  `db.queries.quote_name`. A name holding `%s`, which mysql-connector replaces
  even in quotes, is refused, and a NUL character too: `SqlStatementError`.
- A mark is never put in quotes: `WHERE name = %s` is right,
  `WHERE name = '%s'` is wrong, an injection. mysql-connector puts the value
  into the text itself and quotes a string, so the value gets out of the
  quotes written around its mark. A pattern is a value too, `LIKE %s`, bound
  as `"a%"`.
- A lock held by another connection is waited for `MYSQL_DEFAULT_LOCK_TIMEOUT`
  whole seconds, of a row (`innodb_lock_wait_timeout`) or of a table
  (`lock_wait_timeout`), then `SqlTransientError`.
- A deadlock rolls the whole transaction back. Caught within the block, its
  `SqlTransientError` is raised again by the next statement and by the commit:
  nothing of the block is written. Run on `tx.connection`, or handled within a
  procedure, a deadlock is not seen: the rows before it are lost.
- A DDL, `CREATE TABLE`, `ALTER TABLE`, commits what came before it in the block,
  even when it fails, and each statement after it is committed by itself.
- The rows of `fetch_all` are read from the socket as they come; a block left
  early reads the rest off it, since a connection of MySQL reads one result
  at a time.
- A command cancelled, by a timeout too, leaves its connection in the middle
  of a reply: the block takes no other statement, `SqlTransientError`, the
  connection is closed, the server rolls its transaction back, and another
  opens when next needed. A `COMMIT` cancelled is most often done all the same.
- A connection the server closed, restarted, by a `KILL` or as idle for
  `wait_timeout`, is found by the transaction that takes it, which fails with
  `SqlTransientError`; it is replaced then, so another try passes, one for
  each connection of the pool after a restart.
- `tx.connection` is the `MySQLConnectionAbstract` of `mysql.connector.aio`.

### Configs

Set as environment variables with the prefix of the project
(`APP_MYSQL_DEFAULT_HOST`), in a `--configs-file` or with `--config`.

| Name | Default | Meaning |
|---|---|---|
| `SQL_LOGGING_LEVEL` | `INFO` | the level of the logger of ingot-sql, `ingot_sql` |
| `MYSQL_LOGGING_LEVEL` | `INFO` | the level of the logger of the addon, `ingot_mysql` |
| `MYSQL_DEFAULT_HOST` | `localhost` | the server |
| `MYSQL_DEFAULT_PORT` | `3306` | its port |
| `MYSQL_DEFAULT_USER` | `root` | the user to log in as |
| `MYSQL_DEFAULT_PASSWORD` | | its password, hidden in the listings |
| `MYSQL_DEFAULT_DATABASE` | | the database to use; empty, none |
| `MYSQL_DEFAULT_TIMEOUT` | `10.0` | the seconds to wait to connect, the greeting of the server too |
| `MYSQL_DEFAULT_LOCK_TIMEOUT` | `50` | the whole seconds to wait for a lock |
| `MYSQL_DEFAULT_POOL_SIZE` | `5` | the connections of the pool |

### Bootstraps

The addon ships the bootstraps of what an application writes, of the domain
`ingot-mysql` of
[ak-py-bootstrap](https://ak-py-bootstrap.readthedocs.io/en/stable/);
the tool needs `ingot-mysql` next to it:

```sh
uvx --from ak-py-bootstrap --with ingot-mysql bootstrap describe ingot-mysql/project
```

`ingot-mysql/project` writes the project of an application on MySQL, over
`ingots/project` (which it includes, with its `--name` and `--parent`): the
settings, logging and SQL units over those of the addon, the databases unit
for the others of the application, an entry point and a test. With no name it
is a flat application; with one, a package:

```sh
uvx --from ak-py-bootstrap --with ingot-mysql bootstrap build ingot-mysql/project \
    --name demo-shop --parent shop
```

## Development

Requires [uv](https://docs.astral.sh/uv/) and `make`; uv fetches the
interpreters it needs.

```sh
make                 # the target list
make check           # everything CI runs: lint, test, coverage, wheel-test, cl-check
make format          # isort, black
make all             # build the sdist and the wheel into dist/
```

- Every change users should know about adds a news fragment to `changelog.d/`
  (see [its README](https://github.com/ak-ingots/ingot-mysql/blob/main/changelog.d/README.md)).
- A release is a pull request setting the version (`uv version X.Y.Z`) and
  collating the changelog (`make cl-build VERSION=X.Y.Z`), then the tag
  `vX.Y.Z` on `main`: the `release` workflow publishes the tested build to
  TestPyPI, then to PyPI. Run by hand, it rehearses on TestPyPI only.

## License

[Apache 2.0](https://github.com/ak-ingots/ingot-mysql/blob/main/LICENSE).
