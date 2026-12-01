"""Vercel entrypoint — exposes the PMCursor FastAPI app.

Installed via the pinned pmcursor package; env config (PMCURSOR_*)
is read at app construction on each cold start.
"""

from api.server import app

__all__ = ["app"]
