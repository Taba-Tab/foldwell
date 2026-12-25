"""Imports every module that handles a kind of job, so that the worker knows all of them."""

from app.services import drafts, emails, help, payments

__all__ = ["drafts", "emails", "help", "payments"]
