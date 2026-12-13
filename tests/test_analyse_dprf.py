from __future__ import annotations

from io import BytesIO
from decimal import Decimal

import pytest
from openpyxl import Workbook

from approvisionnement.documents import preparer_fichier_importe
from approvisionnement.analyse_dprf import (
    StructureDPRFNonReconnue,
    analyser_dprf_excel,
)


def creer_dprf(*, montant_total=Decimal("726905"), mismatch=False, montant_declare=True):
    wb = Workbook()
    ws = wb.active
    ws.title = "DPRF_INSTRU ET REGULATI OPEX 26"
    ws.append(["Strategic Business Unit Mining"])
    ws.append(["Industrial Services & Ecosystem"])
    ws.append(["DEMANDE DE PIECES DE RECHANGES ET FOURNITURES"])
    ws.append(["Description Besoin", "besoin en pieces de rechange"])
    ws.append(["N°", "Code Article SAP", "Code ORACLE", "Désignation", "Référence ou Descriptif Technique", "Unité de mesure", "Quantité demandée", "Prix Estimatif", "Valeur en MAD", "Stock"])
    lignes = [
        (1, "80060178", "20211.01705", "CAPTEUR DE PROXIMITE", "3RG40 24-OABOO", "Pce", 30, 1153.9, 34617),
        (2, "80060190", "20211.01996", "DETECTEUR PROXIMITE INDUC", "3RG4014-3KB00", "Pce", 30, 1834.72, 55041.6),
        (3, "80168624", "20488.01061", "MAGNETIC SENSOR", "MM18-00APS-ZC0", "Pce", 30, 1519.47, 45584.1),
        (4, "80080158", "20488.01087", "CONNECTEUR F-C MAGNETIQUE", "DOS-1204-W", "Pce", 30, 140.65, 4219.5),
        (5, "80168618", "20488.01088", "DETECTEUR MAGNETIQUE", "MAG-3010-B", "Pce", 30, 176.54, 5296.2),
        (6, "80024594", "20492.05581", "ARRET URGENCE", "RAMSEY 60-31 E", "Pce", 50, 4297.1, 214855),
        (7, "80079642", "20492.05582", "DEPORT BANDE", "RAMSEY 60-30 E", "Pce", 50, 2800, 140000),
        (8, "80158886", "20677.00027", "SONDE A MERCURE 200D.C.", "20-30HT", "Pce", 4, 3610, 14440),
        (9, "80059971", "20211.22929", "CONTACTEUR DE RENFOCEMENT DU CHAMP 75A", "3TC4817-0AG4", "Pce", 2, 5861, 11722),
        (10, "80086883", "20211.10102", "CARTE CUD1", "C98043-A7001-L1", "Pce", 1, 31500, 31500),
        (11, "80059456", "20211.10155", "CARTE CUD2", "C98043-A7006-L1", "Pce", 1, 29238, 29238),
        (12, "80259258", "20211.22933", "CONTACTEUR DE RENFOCEMENT DU CHAMP 220A", "3TC5217-0AG4", "Pce", 2, 9422, 18844),
        (13, "80060190", "20211.01996", "DETECTEUR PROXIMITE INDUC", "3RG4014-3KB00", "Pce", 30, 1834.72, 55041.6),
        (14, "80112702", "20211.20996", "FIN DE COURS", "3SE5122-OLH60", "Pce", 10, 455.6, 4556),
        (15, "80004264", "20211.21042", "CABLE ETHERNET", "6XV1878-2B", "Pce", 500, 44.62, 22310),
        (16, "80233450", "20211.22930", "BOBINE DU CONTACTEUR", "3TY6483-0BG4", "Pce", 1, 900, 900),
        (17, "80151375", "20211.22931", "CACHE FLAMME", "3TY2482-0A", "Pce", 1, 600, 600),
        (18, "80059970", "20211.22932", "PLOTS DES CONTACTEURS 75A", "3TY2480-0A", "Pce", 4, 1100, 4400),
        (19, "80151374", "20211.22934", "BOBINE DU CONTACTEUR", "3TY6523-0LF4", "Pce", 1, 920, 920),
        (20, "80059969", "20211.22935", "CACHE FLAMME", "3TY2522-0A", "Pce", 1, 620, 620),
        (21, "80233449", "20211.22936", "PLOTS DES CONTACTEURS 220A", "3TY2520-0A", "Pce", 4, 1150, 4600),
        (22, "80266642", "20211.21943", "MODULE SIMOCODE", "3UF7011-1AU00-0", "Pce", 6, 3600, 21600),
        (23, "80059586", "20211.20309", "CABLE DE CONNEXION L=0,3m", "3UF7935-0AA00-0", "Pce", 30, 200, 6000),
    ]
    for ligne in lignes:
        ws.append(list(ligne) + [0])
    if montant_declare:
        total = Decimal("726905") if montant_total is None else Decimal(str(montant_total))
        if mismatch:
            total += Decimal("100")
        ws.append(["Montant total :", None, None, None, None, None, None, None, float(total)])
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def fichier_xlsx(data):
    return preparer_fichier_importe("DPRF_test.xlsx", data)


def test_detecte_feuille_et_lignes_articles():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf()))
    assert resultat.feuille == "DPRF_INSTRU ET REGULATI OPEX 26"
    assert resultat.nombre_lignes == 23
    assert resultat.lignes[0].code_sap == "80060178"
    assert resultat.lignes[0].code_oracle == "20211.01705"
    assert resultat.lignes[0].designation == "CAPTEUR DE PROXIMITE"


def test_recalcule_total_des_lignes():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf()))
    assert resultat.montant_calcule == Decimal("726905")
    assert resultat.nombre_lignes == 23


def test_detecte_total_declare():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf()))
    assert resultat.montant_declare == Decimal("726905")


def test_signale_ecart_entre_total_declare_et_calcule():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf(mismatch=True)))
    assert resultat.montants_coherents is False
    assert resultat.ecart == Decimal("-100")
    assert any("ne concorde pas" in a for a in resultat.avertissements)


def test_montants_coherents_si_egalite():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf()))
    assert resultat.montants_coherents is True
    assert resultat.ecart == Decimal("0")


def test_valeur_de_ligne_peut_etre_recalculee_si_absente():
    wb = Workbook()
    ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, None])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert resultat.montant_calcule == Decimal("250")
    assert any("valeur calculée" in a for a in resultat.avertissements)


def test_ligne_vide_ou_commentaire_ignore():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 250])
    ws.append([None, None, "Observation : achat urgent", None, None, None])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert resultat.nombre_lignes == 1


def test_refuse_classeur_sans_entete_dprf():
    wb = Workbook(); ws = wb.active
    ws.append(["Produit", "Prix", "Quantité"])
    ws.append(["Roulement", 125, 2])
    buf = BytesIO(); wb.save(buf)
    with pytest.raises(StructureDPRFNonReconnue):
        analyser_dprf_excel(fichier_xlsx(buf.getvalue()))


def test_refuse_pdf_pour_analyse_structuree():
    doc = preparer_fichier_importe("dprf.pdf", b"faux pdf")
    with pytest.raises(ValueError, match=".xlsx"):
        analyser_dprf_excel(doc)


def test_refuse_type_invalide():
    with pytest.raises(TypeError):
        analyser_dprf_excel("dprf.xlsx")


def test_reconnait_decimales_virgule_et_separateurs():
    from approvisionnement.analyse_dprf import _decimal_depuis_valeur
    assert _decimal_depuis_valeur("1 153,90") == Decimal("1153.90")
    assert _decimal_depuis_valeur("1.153,90") == Decimal("1153.90")
    assert _decimal_depuis_valeur("1,153.90") == Decimal("1153.90")


def test_resume_donne_statut_concordant():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf()))
    assert resultat.resume()["Contrôle"] == "Montants concordants"


def test_resume_donne_statut_ecart():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf(mismatch=True)))
    assert resultat.resume()["Contrôle"] == "Écart à vérifier"


def test_dprf_invalide_donne_erreur_explicite():
    doc = fichier_xlsx(b"ceci n'est pas un xlsx")
    with pytest.raises(ValueError, match="Impossible d'ouvrir le DPRF Excel"):
        analyser_dprf_excel(doc)


def test_codes_et_reference_sont_extraits():
    resultat = analyser_dprf_excel(fichier_xlsx(creer_dprf()))
    assert resultat.lignes[1].reference_technique == "3RG4014-3KB00"
    assert resultat.lignes[0].unite == "Pce"


def test_une_ligne_avec_ecart_prix_quantite_valeur_est_signalee():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 300])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert any("quantité × prix" in a for a in resultat.avertissements)


def test_total_recalcule_depuis_quantite_et_prix_et_signale_valeur_ligne():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 300])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert resultat.montant_calcule == Decimal("250")
    assert resultat.lignes[0].valeur_declaree == Decimal("300")
    assert resultat.lignes[0].valeur_retenue == Decimal("250")
    assert any("valeur déclarée diffère" in a for a in resultat.avertissements)


def test_signale_ligne_article_avec_quantite_manquante():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 250])
    ws.append(["A2", "O2", "Courroie", None, 75, 150])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert resultat.nombre_lignes == 2
    assert resultat.lignes[1].code_sap == "A2"
    assert resultat.lignes[1].quantite == Decimal("0")  # marqueur technique
    assert any("quantité demandée absente" in a for a in resultat.avertissements)


def test_conserve_les_23_articles_si_toutes_les_quantites_sont_vides():
    wb = Workbook()
    ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    for index in range(1, 24):
        ws.append([f"SAP{index}", f"OR{index}", f"Article {index}", None, 100, 0])
    ws.append([None, None, None, None, "Montant total :", 0])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert resultat.nombre_lignes == 23
    assert all(ligne.quantite == Decimal("0") for ligne in resultat.lignes)
    assert sum("quantité demandée absente" in a for a in resultat.avertissements) == 23
    # Le total nul ne constitue pas une estimation valide : les contrôles bloquants
    # doivent empêcher toute orientation dans le parcours.


def test_ne_signale_pas_les_lignes_observation_sans_quantite():
    wb = Workbook(); ws = wb.active
    ws.append(["Code Article SAP", "Code ORACLE", "Désignation", "Quantité demandée", "Prix Estimatif", "Valeur en MAD"])
    ws.append(["A1", "O1", "Roulement", 2, 125, 250])
    ws.append([None, None, "Observation : achat urgent", None, None, None])
    buf = BytesIO(); wb.save(buf)
    resultat = analyser_dprf_excel(fichier_xlsx(buf.getvalue()))
    assert not any("quantité demandée absente" in a for a in resultat.avertissements)
