# Database migrations (Flask-Migrate / Alembic)

The migration environment is ready. The first revision is generated from the models on a machine
where the dependencies are installed:

```bash
flask --app run.py db migrate -m "initial schema"   # creates migrations/versions/xxxx_initial_schema.py
flask --app run.py db upgrade                       # applies it (SQLite or PostgreSQL)
```

After every model change: `db migrate -m "..."` → review the generated file → `db upgrade`.
Development and the desktop app can also create the tables directly (`AUTO_CREATE_DB=1` / `flask init-db`).
The CI workflow generates and applies the migrations on every push to prove the models are migratable.
