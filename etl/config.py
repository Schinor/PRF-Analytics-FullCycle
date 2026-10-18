"""Caminhos compartilhados por extract, transform e load."""
import os

from dotenv import load_dotenv

load_dotenv()

# Raiz do repositório: usada quando BASE_PATH não está definido no .env
_RAIZ_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

BASE_PATH = os.getenv("BASE_PATH") or _RAIZ_REPO
RAW_DATA_PATH = os.path.join(BASE_PATH, os.getenv("RAW_DATA_PATH") or "data/raw")
PROCESSED_DATA_PATH = os.path.join(BASE_PATH, os.getenv("PROCESSED_DATA_PATH") or "data/processed")
