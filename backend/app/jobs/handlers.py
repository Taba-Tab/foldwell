"""Imports every module that handles a kind of job, so that the worker knows all of them."""

from app.services import emails, payments

__all__ = ["emails", "payments"]
