"""Запуск на хостинге (PythonAnywhere и другие WSGI-серверы)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app import create_app  # noqa: E402

application = create_app()
