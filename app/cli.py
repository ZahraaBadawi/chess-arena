"""
Flask CLI commands:
    flask --app run.py init-db
    flask --app run.py create-admin            (asks for password; never hard-coded)
    flask --app run.py seed                    (development test data only)
"""
from __future__ import annotations

import getpass
import os
import secrets

import click


def register_cli(app):
    from app.extensions import db

    @app.cli.command("init-db")
    def init_db():
        """Create all tables (development / desktop). Production: use `flask db upgrade`."""
        db.create_all()
        from app.services.achievement_service import ensure_defaults
        ensure_defaults()
        click.echo("Database initialised.")

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--email", prompt=True)
    def create_admin(username, email):
        """Create an administrator account with a password typed by the operator."""
        from app.models import User
        from app.services.user_service import AccountError, register
        password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password (min 8, letters+digits): ")
        existing = User.query.filter_by(username=username).first()
        try:
            user = existing or register(username, email, password)
        except AccountError as exc:
            raise click.ClickException(exc.code) from exc
        user.role = "admin"
        db.session.commit()
        click.echo(f"Administrator '{user.username}' ready.")

    @app.cli.command("seed")
    @click.option("--players", default=8, show_default=True)
    def seed(players):
        """Development-only demo players with RANDOM passwords printed once."""
        if app.config.get("ENV_NAME") == "production" or app.config.get("FORCE_HTTPS"):
            raise click.ClickException("Refusing to seed a production database.")
        from app.models import User
        from app.services.user_service import register
        for i in range(1, players + 1):
            name = f"demo_player{i}"
            if User.query.filter_by(username=name).first():
                continue
            pwd = "Demo" + secrets.token_hex(4) + "1"
            register(name, f"{name}@example.test", pwd, language="ar" if i % 2 else "en")
            click.echo(f"{name} / {pwd}")
        click.echo("Seed complete (development only).")
