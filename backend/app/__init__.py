from pathlib import Path

from .envfile import load_env

load_env(Path(__file__).resolve().parents[1] / ".env")   # local development convenience; see envfile.py
