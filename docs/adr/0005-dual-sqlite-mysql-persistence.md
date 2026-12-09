# ADR 0005 — Dual persistence: zero-config SQLite locally, MySQL HeatWave in cloud

- **Status:** Accepted
- **Date:** 2026-12-07
- **Related:** [Data and Storage](../architecture/DATA_AND_STORAGE.md),
  [Deployment](../guides/DEPLOYMENT.md)

## Context

DesignDojo has two very different operators. A developer or CLI user installs the package and
expects `designdojo` to work immediately with no database to provision, and expects their
interviews, traces and quotas to still be there next time. The hosted deployment runs several
users against one container that can be replaced at any moment, so state must outlive the
container and be reachable from a managed service with backups and SSL.

A single backend choice fails one of them: requiring MySQL makes the local install unusable out of
the box; using SQLite in cloud puts durable, multi-user state on a container's local volume.

## Decision

Support **two backends behind one interface**, chosen by configuration.

1. **SQLite (zero-config default).** Used when no `DATABASE_URL` is configured or when a caller
   passes an explicit path. Files:

   | Store | Default path | Setting |
   |---|---|---|
   | Interview checkpoints, sessions, users, shares | `data/checkpoints/interviews.db` | `CHECKPOINT_DB_PATH` |
   | Execution traces (falls back to the user directory if unwritable) | `data/observability/traces.db` | `TRACES_DB_PATH`, `TRACES_FALLBACK_DB_PATH` |
   | Usage quotas and pacers | same file as the checkpointer | follows backend resolution |

   The checkpointer switches the database to WAL (`PRAGMA journal_mode = WAL`), and every
   connection sets `busy_timeout` (default 15 s) so readers and the single writer coexist. Writes
   use short transactions; nothing depends on a second process.

2. **OCI MySQL HeatWave (cloud).** Used when `DATABASE_URL` starts with `mysql://` or
   `mysql+pymysql://`. `core/db.py` parses host, port, user, password, database and the
   `ssl_mode` / `ssl_ca` query parameters, and `resolve_persistence_backend()` routes the
   checkpointer, trace store and usage store to it. `MySQLConfig.safe_dsn` exposes the endpoint
   without credentials for logs and the UI.

3. **One thin adapter.** `DBConnection` wraps `sqlite3.Connection` and `pymysql.Connection`,
   rewrites `?` placeholders to `%s` for MySQL, and provides `begin_transaction()`, `commit()`,
   `rollback()`, `fetchone()` and `fetchall()`. Stores therefore contain one set of SQL strings per
   operation (SQLite upsert vs MySQL upsert, `INSERT OR IGNORE` vs `INSERT IGNORE`) rather than two
   implementations.

4. **Versioned migrations for MySQL only.** `core/migrations.py` discovers
   `designdojo/migrations/mysql/V<YYYYMMDDHHMMSS>__<slug>.sql` files, sorts them by timestamp,
   records a normalized SHA-256 checksum per applied version, and refuses to run when an already
   applied file changed (`MigrationChecksumError`). It takes a MySQL named lock
   (`designdojo_schema_migrations`) so two deploys cannot race. SQLite needs no migration runner:
   the checkpointer creates tables with `CREATE TABLE IF NOT EXISTS` and adds missing ownership /
   metadata columns in place.

5. **Containers point at a volume, not the database.** Compose sets
   `CHECKPOINT_DB_PATH=/var/lib/designdojo/checkpoints/interviews.db` and
   `TRACES_DB_PATH=/var/lib/designdojo/observability/traces.db` on the `designdojo_runtime` volume;
   the MySQL URL comes from OCI Vault as `designdojo-database-url`.

## Consequences

**Positive**

- `pip install dojo-interview-arena && designdojo` persists everything with no setup; deleting the data
  directory is the reset button.
- Cloud gets a managed, SSL-capable database with explicit, checksummed schema history.
- Application code stays backend-agnostic: the same store logic runs against either engine, with
  backend-specific SQL selected in one place. Only the MySQL migration runner has a dedicated test
  (it runs the real SQL against an in-memory SQLite-backed fake connection).
- Migrations are ordinary SQL files, reviewable in a diff and safe to re-run.

**Negative / costs**

- Two SQL dialects mean some queries exist twice and must be kept aligned; a schema change has to
  be made in the SQLite bootstrap (or an in-place column check) *and* in a new MySQL migration.
- MySQL adds `pymysql` and connection-collection concerns (`FOR UPDATE` locking, 10 s connect /
  30 s read-write timeouts) that SQLite does not have.
- SQLite is single-writer; the deployment must stay at one worker while it is the backend, and
  `--workers 1` is therefore mandatory in the container.
- Ops must remember which backend is active: setting `DATABASE_URL` silently switches all stores,
  including usage counters, which may look like a quota reset the first time it changes.
