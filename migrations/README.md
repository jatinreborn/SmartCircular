# Migrations

The application includes Flask-Migrate. After configuring `DATABASE_URL`, create the local Alembic environment once and apply the schema:

```powershell
flask --app run db init
flask --app run db migrate -m "initial schema"
flask --app run db upgrade
```

For this classroom prototype, `scripts/seed.py` calls `db.create_all()` so a fresh SQLite demo can start immediately. Use the migration workflow, rather than `create_all()`, for MySQL or any database with data to preserve.
