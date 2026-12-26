A connection closed by the server, by a restart, a `KILL` or as idle, went back to the
pool, and so did one whose `BEGIN`, `COMMIT` or `ROLLBACK` was cancelled in the middle of
a reply. Both are now replaced. A block that caught a
timeout of a statement and went on read the reply of that one for the next: it is now
refused, `SqlTransientError`. The errors 1053 and 3169, of a server shutting down and of
a `KILL`, are `SqlTransientError`.
