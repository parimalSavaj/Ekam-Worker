# Database rules

- The server owns the schema. The worker never runs DDL. Column and value names are the contract: the
  `CHECK` constraints in the server's migrations decide which statuses, stages and message types exist.
- SQL lives only in repositories (`infrastructure/repositories/<table>/`), behind an interface the use cases use. Values always go
  through parameters (`%s`), never string formatting. Table and column names are constants.
- Writes that must happen together share one transaction: `with pool.connection() as conn, conn.transaction():`.
- (From W2) every state change is guarded by the state it expects (`WHERE status = 'processing' AND stage = %s`) and
  checks `rowcount`. Never read-then-write without the guard.
- (From W8) work queues use `FOR UPDATE SKIP LOCKED`, so several copies never take the same rows.
- Timestamps come from the database (`NOW()`), not from Python, so every copy uses one clock.
- A comparison between a parameter and a literal needs a cast (`%s::text = 'extract'`): PostgreSQL cannot
  guess the type of an untyped parameter.
