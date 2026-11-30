"""Shared project paths, independent of the current working directory."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
DOCS = ROOT / 'docs'
STATE_FILE = DATA / 'state.json'
CATALOG_FILE = DATA / 'catalog.json'
UPDATES_FILE = DATA / 'updates.json'
