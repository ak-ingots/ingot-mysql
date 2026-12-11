**Breaking:** moved to the statements of `ingot-sql` 0.13: the database no
longer compiles a template (`db.compile` is gone), the runners take a
`MysqlStatement`, built by `MysqlTemplate` or by `db.queries.create_template(text)`
of `ingot_mysql.sql.queries`. A template holding a `#`, a `%`, a quote or a
comment is refused: a literal goes as a value, a name as `SqlName`.
