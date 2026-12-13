"""Chargement facultatif de la configuration locale (.env)."""
from pathlib import Path


def charger_configuration() -> None:
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    racine = Path(__file__).resolve().parents[2]
    load_dotenv(racine / ".env", override=False)
