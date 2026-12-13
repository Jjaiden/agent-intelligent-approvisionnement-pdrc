from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import Workbook

from approvisionnement.documents import preparer_fichier_importe
from approvisionnement.analyse_dprf import analyser_dprf_excel
from approvisionnement.controle_dprf import (
    GraviteControle,
    ResultatControleDPRF,
    controler_conformite_dprf,
)


def creer_analyse(*, sap="8001", oracle="20211.001", designation="Roulement",
                  unite="Pce", quantite=2, prix=125, valeur=250,
                  total=250, ajouter_deuxieme=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "DPRF"
    ws.append(["N°", "Code Article SAP", "Code ORACLE", "Désignation",
               "Unité de mesure", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append([1, sap, oracle, designation, unite, quantite, prix, valeur])
    if ajouter_deuxieme is not None:
        ws.append([2, *ajouter_deuxieme])
    if total is not None:
        ws.append(["Montant total :", None, None, None, None, None, None, total])
    buffer = BytesIO()
    wb.save(buffer)
    return analyser_dprf_excel(preparer_fichier_importe("DPRF_controle.xlsx", buffer.getvalue()))


def codes(resultat):
    return {anomalie.code for anomalie in resultat.anomalies}


def test_dprf_complet_et_coherent_est_satisfaisant():
    resultat = controler_conformite_dprf(creer_analyse())
    assert resultat.est_conforme is True
    assert resultat.statut == "Contrôle satisfaisant"
    assert resultat.nombre_bloquants == 0
    assert resultat.anomalies == ()


def test_code_sap_manquant_est_un_avertissement_sans_bloquer_le_calcul():
    analyse = creer_analyse(sap="")
    resultat = controler_conformite_dprf(analyse)
    anomalie = next(a for a in resultat.anomalies if a.code == "CODE_SAP_MANQUANT")
    assert anomalie.gravite is GraviteControle.AVERTISSEMENT
    assert resultat.nombre_bloquants == 0
    assert analyse.montant_calcule == Decimal("250")


def test_absence_des_deux_codes_ne_bloque_pas_le_calcul():
    analyse = creer_analyse(sap="", oracle="")
    resultat = controler_conformite_dprf(analyse)
    assert {"CODE_SAP_MANQUANT", "CODE_ORACLE_MANQUANT"}.issubset(codes(resultat))
    assert resultat.nombre_bloquants == 0
    assert analyse.montant_calcule == Decimal("250")


def test_code_oracle_manquant_est_un_avertissement_sans_bloquer_le_calcul():
    analyse = creer_analyse(oracle="")
    resultat = controler_conformite_dprf(analyse)
    anomalie = next(a for a in resultat.anomalies if a.code == "CODE_ORACLE_MANQUANT")
    assert anomalie.gravite is GraviteControle.AVERTISSEMENT
    assert resultat.nombre_bloquants == 0
    assert analyse.montant_calcule == Decimal("250")


def test_designation_manquante_est_bloquante():
    resultat = controler_conformite_dprf(creer_analyse(designation=""))
    assert "DESIGNATION_MANQUANTE" in codes(resultat)


@pytest.mark.parametrize("quantite", [0, -1])
def test_quantite_nulle_ou_negative_est_bloquante(quantite):
    # La ligne reste analysable pour permettre au contrôle de signaler la quantité.
    resultat = controler_conformite_dprf(creer_analyse(quantite=quantite, valeur=0, total=0))
    assert "QUANTITE_NON_POSITIVE" in codes(resultat)


def test_prix_negatif_est_bloquant():
    resultat = controler_conformite_dprf(creer_analyse(prix=-125, valeur=-250, total=-250))
    assert "PRIX_NEGATIF" in codes(resultat)


def test_prix_nul_est_un_avertissement():
    resultat = controler_conformite_dprf(creer_analyse(prix=0, valeur=0, total=0))
    assert "PRIX_NUL_A_VERIFIER" in codes(resultat)
    assert resultat.est_conforme is True


def test_unite_manquante_est_un_avertissement():
    resultat = controler_conformite_dprf(creer_analyse(unite=""))
    assert "UNITE_MANQUANTE" in codes(resultat)
    assert resultat.nombre_avertissements == 1


def test_valeur_de_ligne_absente_est_signalee():
    resultat = controler_conformite_dprf(creer_analyse(valeur=None))
    assert "VALEUR_LIGNE_ABSENTE" in codes(resultat)


def test_ecart_valeur_ligne_est_bloquant():
    resultat = controler_conformite_dprf(creer_analyse(valeur=300))
    assert "ECART_VALEUR_LIGNE" in codes(resultat)
    assert resultat.est_conforme is False


def test_ecart_total_est_bloquant():
    resultat = controler_conformite_dprf(creer_analyse(total=350))
    assert "ECART_TOTAL" in codes(resultat)
    assert resultat.est_conforme is False


def test_total_declare_absent_est_un_avertissement():
    resultat = controler_conformite_dprf(creer_analyse(total=None))
    assert "TOTAL_DECLARE_ABSENT" in codes(resultat)
    assert resultat.est_conforme is True


def test_doublon_article_est_signale_sans_rejet_automatique():
    # Les mêmes références peuvent apparaître dans plusieurs lignes selon le besoin.
    resultat = controler_conformite_dprf(creer_analyse(
        ajouter_deuxieme=["8001", "20211.001", "Roulement", "Pce", 1, 125, 125],
        total=375,
    ))
    assert "ARTICLE_DUPLIQUE" in codes(resultat)
    assert resultat.est_conforme is True


def test_ligne_avec_quantite_manquante_est_signalee_comme_bloquante():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 250])
    ws.append(["A2", "O2", "Courroie", None, 75, 150])
    ws.append(["Montant total :", None, None, None, None, 325])
    buf = BytesIO(); wb.save(buf)
    analyse = analyser_dprf_excel(preparer_fichier_importe("DPRF_incomplet.xlsx", buf.getvalue()))
    resultat = controler_conformite_dprf(analyse)
    assert "QUANTITE_NON_POSITIVE" in codes(resultat)
    assert "LIGNE_ARTICLE_INCOMPLETE" not in codes(resultat)
    assert resultat.est_conforme is False


def test_ligne_sans_prix_et_sans_valeur_est_bloquante():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 250])
    ws.append(["A2", "O2", "Courroie", 1, None, None])
    ws.append(["Montant total :", None, None, None, None, 250])
    buf = BytesIO(); wb.save(buf)
    analyse = analyser_dprf_excel(preparer_fichier_importe("DPRF_non_chiffrable.xlsx", buf.getvalue()))
    resultat = controler_conformite_dprf(analyse)
    assert "LIGNE_NON_CHIFFRABLE" in codes(resultat)


def test_resultat_expose_un_resume_pour_interface():
    resultat = controler_conformite_dprf(creer_analyse(unite=""))
    lignes = resultat.vers_dictionnaires()
    assert lignes[0]["Niveau"] == GraviteControle.AVERTISSEMENT.value
    assert "Constat" in lignes[0]


def test_refuse_un_objet_autre_qu_une_analyse_dprf():
    with pytest.raises(TypeError, match="AnalyseDPRF"):
        controler_conformite_dprf("pas une analyse")


def test_statut_conforme_avec_points_a_verifier():
    resultat = controler_conformite_dprf(creer_analyse(prix=0, valeur=0, total=0))
    assert resultat.statut == "Conforme avec points à vérifier"


def test_tolerance_d_un_centime_sur_le_total():
    resultat = controler_conformite_dprf(creer_analyse(total=Decimal("250.01")))
    assert "ECART_TOTAL" not in codes(resultat)


def test_23_quantites_manquantes_ne_sont_pas_comptees_deux_fois():
    wb = Workbook(); ws = wb.active
    ws.append(["N°", "Code Article SAP", "Code ORACLE", "Désignation",
               "Unité de mesure", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    for i in range(1, 24):
        ws.append([i, f"SAP{i}", f"ORC{i}", f"Article {i}", "Pce", None, 100, 0])
    ws.append(["Montant total :", None, None, None, None, None, None, 0])
    buf = BytesIO(); wb.save(buf)
    analyse = analyser_dprf_excel(preparer_fichier_importe("DPRF_23_quantites_absentes.xlsx", buf.getvalue()))
    resultat = controler_conformite_dprf(analyse)
    assert resultat.nombre_bloquants == 23
    assert sum(a.code == "QUANTITE_NON_POSITIVE" for a in resultat.anomalies) == 23
    assert sum(a.code == "LIGNE_ARTICLE_INCOMPLETE" for a in resultat.anomalies) == 0
