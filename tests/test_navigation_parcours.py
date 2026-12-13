from pathlib import Path
import ast


def _source_page() -> str:
    return (Path(__file__).resolve().parents[1] / "pages" / "1_Parcours_dossier.py").read_text(encoding="utf-8")


def test_navigation_interne_est_independante_du_statut_metier():
    source = _source_page()
    arbre = ast.parse(source)
    fonctions = {n.name for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    assert "_afficher_navigation_etapes" in fonctions
    assert "_etape_recommandee" in fonctions
    assert "_nombre_etapes_atteintes" in fonctions
    assert '"etapes_par_dossier"' in source
    assert '"etats_connus_par_dossier"' in source


def test_navigation_propose_un_retour_et_un_avancement_internes():
    source = _source_page()
    assert "← Étape précédente" in source
    assert "Étape suivante →" in source
    assert "_afficher_parcours_cession_etape(dossier)" in source
    assert "_afficher_parcours_achat(dossier)" in source


def test_retour_etape_ne_modifie_pas_le_statut_du_dossier():
    source = _source_page()
    debut = source.index("def _afficher_navigation_etapes(")
    fin = source.index("def _reinitialiser_dossier(", debut)
    navigation = source[debut:fin]
    assert "st.session_state.etapes_par_dossier" in navigation
    assert "_enregistrer_dossier(" not in navigation
    assert "replace(" not in navigation
