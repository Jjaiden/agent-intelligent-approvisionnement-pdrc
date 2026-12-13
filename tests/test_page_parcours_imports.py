"""Régressions statiques des dépendances appelées par le parcours Streamlit."""
from pathlib import Path
import ast


def test_page_parcours_importe_reference_dossier_utilisee_pour_preparer_le_courrier():
    page = Path(__file__).resolve().parents[1] / "pages" / "1_Parcours_dossier.py"
    arbre = ast.parse(page.read_text(encoding="utf-8"))
    importe = any(
        isinstance(noeud, ast.ImportFrom)
        and noeud.module == "approvisionnement.identifiants"
        and any(alias.name == "reference_dossier" for alias in noeud.names)
        for noeud in ast.walk(arbre)
    )
    appele = any(
        isinstance(noeud, ast.Call)
        and isinstance(noeud.func, ast.Name)
        and noeud.func.id == "reference_dossier"
        for noeud in ast.walk(arbre)
    )
    assert importe and appele
