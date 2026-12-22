"""Compose the Step 3 application without changing backend/main.py."""
from backend.main import app
from .api import router

app.include_router(router)
