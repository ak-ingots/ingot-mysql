**Breaking:** on ingot-sql 0.16, whose statements it takes ([changelog](https://github.com/ak-ingots/ingot-sql/blob/main/CHANGELOG.md)): a text made once and bound to the values of each call.

  - `MysqlTemplate` and `db.queries.create_template` are gone, with no alias: write the text, `%s` for a value, then `Statement(text).bind(...)`. Code of any backend takes `db.queries.generate_placeholders()` and `db.queries.quote_name(name)`.
  - Nothing reads a text now, where a template refused quotes and `%`. Never put a mark in quotes, `'%s'`: it is an injection. No literal `%s` beside values, bind the format.
  - The type arguments of `MysqlStatement` were the row and are now the values: mypy does not tell an old annotation left as it was.
  - `Mysql` and `MysqlStatement` are imported from `ingot_mysql.sql.queries`; its module `data` is gone.
