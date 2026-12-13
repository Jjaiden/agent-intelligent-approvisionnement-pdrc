from pathlib import Path
import re


def test_all_home_page_links_reference_existing_pages():
    project_root = Path(__file__).resolve().parents[1]
    app_source = (project_root / "app.py").read_text(encoding="utf-8")
    targets = re.findall(r'"(pages/[^"]+\.py)"', app_source)
    assert len(targets) == 5
    for target in targets:
        assert (project_root / target).is_file(), f"Page introuvable : {target}"


def test_traceability_page_uses_windows_safe_filename():
    pages = Path(__file__).resolve().parents[1] / "pages"
    assert (pages / "6_Historique_et_exports.py").is_file()
    assert not list(pages.glob("6_*Tra*Exports.py"))


def test_page_courriels_n_expose_pas_les_diagnostics_techniques():
    project_root = Path(__file__).resolve().parents[1]
    source = (project_root / "pages" / "4_Centre_courriels.py").read_text(encoding="utf-8")
    assert "Tester la connexion SMTP" not in source
    assert "Tester la connexion IMAP" not in source
    assert "État de la configuration de messagerie" not in source


def test_page_analyse_ia_est_supprimee_et_absente_de_la_navigation():
    project_root = Path(__file__).resolve().parents[1]
    assert not (project_root / "pages" / "5_Analyse_IA.py").exists()
    app_source = (project_root / "app.py").read_text(encoding="utf-8")
    assert "pages/5_Analyse_IA.py" not in app_source


def test_page_configuration_des_destinataires_est_referencee():
    project_root = Path(__file__).resolve().parents[1]
    page = project_root / "pages" / "3_Configuration_validations.py"
    assert page.is_file()
    source = page.read_text(encoding="utf-8")
    for role in ("Responsable du BDM", "Responsable N-2", "Responsable N-1", "Chef de mine / Directeur de Site"):
        assert role in source
    assert "enregistrer_adresses_validation" in source
    assert "Destinataires des demandes de cession" in source
    assert "enregistrer_adresses_cession" in source


def test_limite_streamlit_alignee_sur_20_mo():
    project_root = Path(__file__).resolve().parents[1]
    config = (project_root / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert "maxUploadSize = 20" in config
