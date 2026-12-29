"""Local operator CLI for administrative bootstrap tasks."""

from __future__ import annotations

import getpass
import sys

import typer

from app.core.database import SessionLocal
from app.services.auth_service import create_admin_account

cli = typer.Typer(add_completion=False, help="BlueCarbon Sentinel backend operator utilities.")


@cli.command("create-admin")
def create_admin(
    email: str = typer.Option(..., "--email", help="Administrator email address"),
    full_name: str = typer.Option(..., "--full-name", help="Administrator full name"),
) -> None:
    """Create an initial ADMIN account using an interactive hidden password prompt."""
    password = getpass.getpass("Enter administrator password (min 10 chars, upper/lower/digit): ")
    confirm = getpass.getpass("Confirm administrator password: ")
    if password != confirm:
        typer.echo("Passwords do not match.", err=True)
        sys.exit(1)

    with SessionLocal() as db:
        try:
            admin = create_admin_account(db, email=email, full_name=full_name, password=password)
        except ValueError as exc:
            typer.echo(f"Error: {exc}", err=True)
            sys.exit(1)

    typer.echo(f"Created ADMIN account: {admin.email} (id={admin.id})")


if __name__ == "__main__":
    cli()
