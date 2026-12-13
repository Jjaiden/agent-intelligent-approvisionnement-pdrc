from hashlib import sha256

import pytest

from approvisionnement.documents import (
    FORMATS_AUTORISES,
    FichierImporte,
    TAILLE_MAX_FICHIER_OCTETS,
    preparer_fichier_importe,
)


@pytest.mark.parametrize("extension", sorted(FORMATS_AUTORISES))
def test_accepte_tous_les_formats_autorises(extension):
    resultat = preparer_fichier_importe(f"piece{extension}", b"contenu")
    assert isinstance(resultat, FichierImporte)
    assert resultat.extension == extension


def test_accepte_extension_majuscule():
    resultat = preparer_fichier_importe("DPRF.PDF", b"contenu")
    assert resultat.extension == ".pdf"


def test_nettoie_un_chemin_et_ne_garde_que_le_nom():
    resultat = preparer_fichier_importe(r"C:\\fakepath\\DPRF.pdf", b"contenu")
    assert resultat.nom == "DPRF.pdf"


def test_calcule_taille_et_empreinte():
    contenu = b"document de test"
    resultat = preparer_fichier_importe("DPRF.pdf", contenu)
    assert resultat.taille_octets == len(contenu)
    assert resultat.empreinte_sha256 == sha256(contenu).hexdigest()


def test_resume_ne_contient_pas_le_contenu_binaire():
    resultat = preparer_fichier_importe("DPRF.pdf", b"contenu")
    resume = resultat.resume()
    assert resume["Document"] == "DPRF.pdf"
    assert resume["Format"] == "PDF"
    assert "contenu" not in resume


def test_refuse_nom_vide():
    with pytest.raises(ValueError, match="nom du fichier"):
        preparer_fichier_importe("  ", b"contenu")


def test_refuse_contenu_vide():
    with pytest.raises(ValueError, match="fichier est vide"):
        preparer_fichier_importe("DPRF.pdf", b"")


def test_refuse_extension_non_autorisee():
    with pytest.raises(ValueError, match="Format non pris en charge"):
        preparer_fichier_importe("script.exe", b"contenu")


def test_refuse_fichier_trop_volumineux():
    with pytest.raises(ValueError, match="taille maximale"):
        preparer_fichier_importe("DPRF.pdf", b"12345", taille_max_octets=4)


def test_accepte_fichier_a_la_limite_exacte():
    resultat = preparer_fichier_importe("DPRF.pdf", b"12345", taille_max_octets=5)
    assert resultat.taille_octets == 5


def test_refuse_type_de_contenu_invalide():
    with pytest.raises(TypeError, match="forme binaire"):
        preparer_fichier_importe("DPRF.pdf", "contenu")  # type: ignore[arg-type]


def test_limite_par_defaut_est_de_20_mo():
    assert TAILLE_MAX_FICHIER_OCTETS == 20 * 1024 * 1024


def test_persiste_et_recharge_un_document_avec_verification_sha256(tmp_path):
    from approvisionnement.documents import sauvegarder_fichiers_dossier, charger_fichiers_dossier
    doc = preparer_fichier_importe("DPRF.pdf", b"contenu de test")
    meta = sauvegarder_fichiers_dossier("PDRC-TEST-01", {"DPRF": doc}, str(tmp_path))
    assert meta[0]["sha256"] == doc.empreinte_sha256
    restored = charger_fichiers_dossier("PDRC-TEST-01", meta, str(tmp_path))
    assert restored["DPRF"].contenu == b"contenu de test"


def test_recharge_ignore_une_piece_dont_empreinte_ne_correspond_pas(tmp_path):
    from approvisionnement.documents import sauvegarder_fichiers_dossier, charger_fichiers_dossier
    doc = preparer_fichier_importe("DPRF.pdf", b"contenu initial")
    meta = sauvegarder_fichiers_dossier("PDRC-TEST-02", {"DPRF": doc}, str(tmp_path))
    path = tmp_path / "PDRC-TEST-02" / "documents" / meta[0]["nom_stockage"]
    path.write_bytes(b"contenu modifie")
    assert charger_fichiers_dossier("PDRC-TEST-02", meta, str(tmp_path)) == {}
