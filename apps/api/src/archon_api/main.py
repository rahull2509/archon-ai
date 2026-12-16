"""ASGI entrypoint for uvicorn (e.g. ``uvicorn archon_api.main:app``)."""

from __future__ import annotations

from archon_api.app import create_app

app = create_app()
