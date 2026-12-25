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

**Status:** pre-alpha. The database of MySQL, its pool, the `BaseSqlTemplate`
of its statements, and the contract of ingot-sql passed against MySQL 8.4.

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
them. A statement is built from a template of MySQL, `MysqlTemplate`,
declared once, then run by a transaction:

```python
from ingot_mysql.sql.queries import MysqlTemplate
from ingot_sql.sql import SqlName

ADD_USER = MysqlTemplate("INSERT INTO {} (name, age) VALUES ({}, {})")

db = await self.project.sql.databases.default
statement = ADD_USER.build(SqlName("users"), name, age)
async with db.transaction() as tx:
    await tx.execute(statement)
```

The statement is a `MysqlStatement`: mypy refuses one of another dialect, run
or given as a fragment. Code written once for any backend takes the same
`BaseSqlTemplate` from the database, `db.queries.create_template(text)`.

**The text of a template is code of its author alone.** Give the data of
outside as params, the names as `SqlName`, never by an f-string or a
concatenation: mypy takes any `str` for a `LiteralString`, and the check of a
template catches slips, not those. Test each new template on a real database.

MySQL adds a few of its own:

- A value is bound as `%s`, escaped into the text by mysql-connector.
- A template holding a `#` or a `%` is refused, a quote or a comment too:
  modulo is `MOD()`, a literal or a pattern of `LIKE` is a value.
- A name is quoted by backticks, a backtick of it doubled. A name holding
  `%s`, which mysql-connector replaces even in quotes, is refused; another `%`
  is itself. A NUL character in a name is refused.
- A lock held by another connection is waited for `MYSQL_DEFAULT_LOCK_TIMEOUT`
  whole seconds, of a row (`innodb_lock_wait_timeout`) or of a table
  (`lock_wait_timeout`), then `SqlTransientError`.
- The rows of `fetch_all` are read from the socket as they come; a block left
  early reads the rest off it, since a connection of MySQL reads one result
  at a time.
- A statement cancelled leaves its connection in the middle of a reply: the
  connection is closed, the server rolls its transaction back, and another
  opens when next needed.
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
| `MYSQL_DEFAULT_TIMEOUT` | `10.0` | the seconds to wait to connect |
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
