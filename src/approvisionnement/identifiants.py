"""Références lisibles pour l'affichage des dossiers."""
from __future__ import annotations

import re


def reference_dossier(case_id: str) -> str:
    """Retourne une référence courte et stable sans exposer l'UUID complet.

    Les identifiants métier courts déjà lisibles sont conservés. Les UUID et
    identifiants longs sont compactés en une référence d'affichage déterministe.
    L'identifiant original reste utilisé en interne pour la base et les courriels.
    """
    value = str(case_id or "").strip()
    if not value:
        return "Dossier non identifié"
    if len(value) <= 24 and re.fullmatch(r"[A-Za-z0-9_-]+", value):
        return value
    compact = re.sub(r"[^A-Za-z0-9]", "", value).upper()
    return f"PDRC-{compact[:12]}" if compact else "Dossier non identifié"
