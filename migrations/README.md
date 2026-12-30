# Phase 3C database upgrade

Run PowerShell from the repository root with the existing virtual environment. The disposable faculty demo uses its own in-memory schema and needs no migration.

## What changes

The dedicated Flask-Migrate directory `migrations/phase3c` records revision `phase3c_02` in `smartcircular_phase3c_version`. It leaves an installation's original `alembic_version` alone. No stamp, init, autogeneration, reseed or downgrade is needed.

Upgrading from `phase3c_01` adds only `signature_reviews`. It stores advisory observations, small private preview images and optional administrator decisions. Existing circulars remain unreviewed.

On an empty database the revision creates the application schema. On an existing installation it checks expected table names, columns and primary keys before adding missing tables. It preserves the existing rows and identifiers. The new tables are `recipient_engagement` and `notification_reads` keyed by recipient, and `circular_revisions` linking two circulars. There is no inferred opening history. An incompatible baseline stops the upgrade. If only `circular_eligibilities.maximum_cgpa` is missing, review the older `scripts/migrate_max_cgpa.py` upgrade on the copy first. Investigate any other mismatch before proceeding.

## Missing-table warning

The first non-static request in each Flask process checks for missing application tables, including the signature review table. If any are absent, the application returns HTTP 503 with the missing names and upgrade commands. The health endpoint reports the same condition. The check retries until successful and then caches success for that process. No schema changes run on startup. Flask-Migrate remains available while the web application is unavailable.

Check the database target first. If it is wrong, correct the configuration and restart. If it is an older installation, follow the backup and rehearsal steps below. Do not initialize, stamp or seed the database to clear this warning. Table presence alone cannot verify column compatibility, indexes, constraints or data integrity.

## Rehearse on an isolated copy

1. Stop all application writers. Create and verify a restorable backup of the database and uploaded documents. Use a consistent SQLite backup including committed WAL changes or an appropriate MySQL dump and restore. Keep an untouched backup separate from the rehearsal copy.
2. Restore to a separate, existing test database. Record counts and sample IDs for circulars, recipients and completed tasks with their timestamps. For MySQL use InnoDB with compatible foreign key types. MySQL DDL can commit independently, so test against the intended server version before rollout.
3. Open a **new PowerShell session** in the project root. For SQLite substitute the path to your restored copy. The existence check avoids silently creating a new file.

```powershell
$copy = (Resolve-Path -LiteralPath 'D:\Backups\SmartCircular-trial.db' -ErrorAction Stop).Path
$env:DATABASE_URL = 'sqlite:///' + $copy.Replace('\','/')
.\.venv\Scripts\python.exe -m flask --app run db upgrade -d migrations/phase3c
.\.venv\Scripts\python.exe -m flask --app run db current -d migrations/phase3c
```

For MySQL configure the rehearsal session's `DATABASE_URL` securely for the isolated clone instead of using the SQLite lines. Run the same two Flask commands. Keep credentials out of terminal history and source control.

4. Check each exit status, expect `phase3c_02 (head)`, compare counts, IDs, assignments and completion timestamps, and verify the four new tables. Close the rehearsal shell to discard its temporary override. If anything fails, leave the original database offline and investigate on a fresh copy.

## Apply after a successful rehearsal

Keep writers stopped. In a fresh shell verify the configured target and backup. Existing environment variables can override the project's configuration. Run each command separately and stop on errors.

```powershell
.\.venv\Scripts\python.exe -m flask --app run db upgrade -d migrations/phase3c
.\.venv\Scripts\python.exe -m flask --app run db current -d migrations/phase3c
```

Repeat the data checks above. Start the local application only after verification.

```powershell
.\.venv\Scripts\python.exe -m flask --app run run --host 127.0.0.1 --port 5000
```

Rollback requires restoring the verified backup together with the corresponding application version. Downgrade refuses to drop activity history. Automated tests exercise fresh, populated and incompatible SQLite schemas and the Flask CLI. Schema SQL also compiles in an offline MySQL dialect test. A live MySQL upgrade remains a deployment check.
