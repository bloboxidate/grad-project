# PoliSync — Alembic migrations

This directory holds the Alembic migration scripts for the PoliSync database.

## Baseline

The first revision (`0001_baseline.py`) captures the schema that used to be
created at runtime by `db.init_db()` + the ad-hoc `ALTER TABLE` statements in
`db.py`. Running it against an empty DB produces the same tables/columns that
the app expects.

## Running migrations

Always run alembic from the `backend/` directory so relative paths and
`alembic.ini` resolve correctly.

Upgrade to head (creates tables if they do not exist):

```bash
cd backend
alembic upgrade head
```

Stamp an existing DB that was previously created by `init_db` (so Alembic
knows to start from the baseline revision and does not try to re-create
tables):

```bash
cd backend
alembic stamp head
```

Create a new migration (after editing `models.py`):

```bash
cd backend
alembic revision --autogenerate -m "describe change"
# Review the generated file in migrations/versions/*.py — autogenerate is
# not perfect, especially with SQLite. Adjust by hand if needed.
alembic upgrade head
```

## SQLite gotcha

SQLite cannot `ALTER` columns directly. `env.py` sets `render_as_batch=True`
when the URL starts with `sqlite:`, which makes Alembic do the
table-copy-and-rename dance automatically. This is required for any
migration that modifies or drops a column on SQLite.
