"""Vercel entrypoint — exposes the Attestline FastAPI app.

Installed via the pinned attestline package; env config (ATTESTLINE_*)
is read at app construction on each cold start.
"""

from api.server import app

__all__ = ["app"]
