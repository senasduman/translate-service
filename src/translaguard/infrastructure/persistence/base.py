"""Declarative base shared by persistence models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for ORM models and Alembic metadata discovery."""
