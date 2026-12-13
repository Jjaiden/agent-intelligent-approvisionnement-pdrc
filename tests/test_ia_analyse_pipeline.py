from decimal import Decimal

import pytest

from approvisionnement.analyse_dprf import AnalyseDPRF, LigneDPRF
from approvisionnement.controle_dprf import (
    AnomalieDPRF,
    GraviteControle,
    ResultatControleDPRF,
)
from approvisionnement.extraction import ResultatExtraction
from approvisionnement.ia.analyse import (
    EtatExtraction,
    StatutControlePython,
)
from approvisionnement.ia.analyse.pipeline import (
    DocumentPipeline,
    construire_entree_analyse,
)


def resultat_extraction(
    texte="Texte de justification exploitable.", *, avertissement=None, tronque=False
):
    return ResultatExtraction(
        nom_document="Justification.docx",
        extension=".docx",
        texte=texte,
        avertissement=avertissement,
        tronque=tronque,
    )


def ligne_dprf(
    *, numero="1", designation="Roulement SKF 6205", quantite=Decimal("2"),
    reference="6205-2RS", code_sap="80001234", code_oracle="20211.001",
    prix=Decimal("125"), valeur=Decimal("250"),
):
    return LigneDPRF(
        numero=numero,
        code_sap=code_sap,
        code_oracle=code_oracle,
        designation=designation,
        reference_technique=reference,
        unite="Pce",
        quantite=quantite,
        prix_estimatif=prix,
        valeur_declaree=valeur,
        valeur_retenue=quantite * prix,
    )


def analyse_dprf(*lignes):
    return AnalyseDPRF(
        nom_document="DPRF.xlsx",
        feuille="DPRF",
        lignes=tuple(lignes or (ligne_dprf(),)),
        montant_calcule=Decimal("250"),
        montant_declare=Decimal("250"),
        ecart=Decimal("0"),
        montants_coherents=True,
    )


def test_document_complet_est_converti_avec_type_et_identifiant():
    entree = construire_entree_analyse(
        case_id="D-001", criticite=4, procedure_code="GRE_A_GRE",
        documents=(DocumentPipeline("DOC-1", "Justification.docx", "LETTRE", resultat_extraction()),),
    )
    document = entree.documents[0]
    assert document.id_document == "DOC-1"
    assert document.etat_extraction is EtatExtraction.COMPLETE
    assert document.texte_extrait == "Texte de justification exploitable."


def test_pages_pdf_sont_reprises_depuis_les_marqueurs_extraction():
    extraction = ResultatExtraction(
        nom_document="devis.pdf", extension=".pdf",
        texte="[Page 1]\nPremière page\n[Page 3]\nTroisième page",
        nombre_pages=4,
    )
    entree = construire_entree_analyse(
        case_id="D-002", criticite=3, procedure_code="CONSULTATION",
        documents=(DocumentPipeline("DOC-PDF", "devis.pdf", "DEVIS", extraction),),
    )
    assert entree.documents[0].pages_extraites == (1, 3)


def test_extraction_avec_avertissement_est_partielle():
    entree = construire_entree_analyse(
        case_id="D-003", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-1", "doc.pdf", "JUSTIFICATIF", resultat_extraction(avertissement="Quelques pages sans texte.")),),
    )
    assert entree.documents[0].etat_extraction is EtatExtraction.PARTIELLE
    assert "Quelques pages sans texte." in entree.documents[0].limites_extraction


def test_extraction_tronquee_est_partielle_et_signalee():
    entree = construire_entree_analyse(
        case_id="D-004", criticite=2, procedure_code="ACC",
        documents=(DocumentPipeline("DOC-1", "doc.docx", "LETTRE", resultat_extraction(tronque=True)),),
    )
    doc = entree.documents[0]
    assert doc.etat_extraction is EtatExtraction.PARTIELLE
    assert any("tronqué" in limite for limite in doc.limites_extraction)


def test_document_sans_texte_est_marque_illisible():
    extraction = ResultatExtraction(
        nom_document="scan.pdf", extension=".pdf", texte="",
        avertissement="Aucun texte sélectionnable.",
    )
    entree = construire_entree_analyse(
        case_id="D-005", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-1", "scan.pdf", "JUSTIFICATIF", extraction),),
    )
    assert entree.documents[0].etat_extraction is EtatExtraction.ILLISIBLE


def test_erreur_extraction_string_est_conservee_comme_limite():
    entree = construire_entree_analyse(
        case_id="D-006", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-1", "fichier.xls", "DPRF_ANNEXE", "Fichier illisible."),),
    )
    assert entree.documents[0].etat_extraction is EtatExtraction.ILLISIBLE
    assert "Fichier illisible." in entree.documents[0].limites_extraction[0]


def test_absence_de_resultat_extraction_est_signalee():
    entree = construire_entree_analyse(
        case_id="D-007", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-1", "doc.pdf", "JUSTIFICATIF", None),),
    )
    assert entree.documents[0].etat_extraction is EtatExtraction.ILLISIBLE
    assert "pas encore été effectuée" in entree.documents[0].limites_extraction[0]


def test_dprf_structure_transmet_aussi_les_donnees_financieres_python():
    analyse = analyse_dprf(ligne_dprf(prix=Decimal("12345.67"), valeur=Decimal("24691.34")))
    extraction = ResultatExtraction(
        nom_document="DPRF.xlsx", extension=".xlsx",
        texte="Code SAP | Désignation | Prix estimatif | Valeur en MAD\n80001234 | Roulement | 12345.67 | 24691.34",
    )
    entree = construire_entree_analyse(
        case_id="D-008", criticite=4, procedure_code="GRE_A_GRE",
        documents=(DocumentPipeline("DOC-DPRF", "DPRF.xlsx", "DPRF", extraction),),
        analyse_dprf=analyse,
    )
    assert len(entree.documents) == 1
    doc = entree.documents[0]
    assert doc.id_document == "DOC-DPRF"
    assert doc.type_document == "DPRF_STRUCTURE_DESCRIPTIVE"
    assert doc.etat_extraction is EtatExtraction.COMPLETE
    assert "Référence technique : 6205-2RS" in doc.texte_extrait
    assert "Prix estimatif unitaire (DH) : 12345.67" in doc.texte_extrait
    assert "Valeur déclarée de ligne (DH) : 24691.34" in doc.texte_extrait
    assert "Montant recalculé à partir des lignes : 250 DH" in doc.texte_extrait
    assert len(entree.lignes_dprf) == 1
    assert entree.lignes_dprf[0].designation == "Roulement SKF 6205"
    assert entree.lignes_dprf[0].quantite == Decimal("2")


def test_vue_descriptive_dprf_ajoute_un_controle_informatif():
    entree = construire_entree_analyse(
        case_id="D-009", criticite=4, procedure_code="GRE_A_GRE",
        analyse_dprf=analyse_dprf(),
    )
    controle = next(c for c in entree.controles_python if c.code_regle == "DPRF_VUE_DESCRIPTIVE_SANS_FINANCES")
    assert controle.statut is StatutControlePython.OK
    assert "calculs et la décision de concordance restent exclusivement déterminés par Python" in controle.message


def test_dprf_structure_est_cree_meme_si_document_non_fourni_separement():
    entree = construire_entree_analyse(
        case_id="D-010", criticite=1, procedure_code="NORMALE",
        analyse_dprf=analyse_dprf(),
    )
    assert entree.documents[0].id_document == "DOC-DPRF-STRUCTURE"
    assert entree.documents[0].nom_fichier == "DPRF.xlsx"


def test_lignes_dprf_contiennent_donnees_descriptives_sans_finances():
    entree = construire_entree_analyse(
        case_id="D-011", criticite=1, procedure_code="NORMALE",
        analyse_dprf=analyse_dprf(),
    )
    ligne = entree.lignes_dprf[0]
    assert ligne.code_sap == "80001234"
    assert ligne.code_oracle == "20211.001"
    assert ligne.quantite == Decimal("2")
    assert not hasattr(ligne, "prix_estimatif")
    assert not hasattr(ligne, "valeur_declaree")


def test_quantite_non_positive_n_est_pas_convertie_en_ligne_ia():
    entree = construire_entree_analyse(
        case_id="D-012", criticite=1, procedure_code="NORMALE",
        analyse_dprf=analyse_dprf(ligne_dprf(quantite=Decimal("0"))),
    )
    assert entree.lignes_dprf == ()
    # La ligne reste visible dans la vue descriptive de la source documentaire.
    assert "Quantité : 0" in entree.documents[0].texte_extrait


def test_controles_bloquants_sont_convertis_en_statut_bloquant():
    analyse = analyse_dprf()
    controle = ResultatControleDPRF(
        nom_document="DPRF.xlsx",
        anomalies=(AnomalieDPRF("ECART_TOTAL", GraviteControle.BLOQUANT, "Écart détecté."),),
    )
    entree = construire_entree_analyse(
        case_id="D-013", criticite=1, procedure_code="NORMALE",
        analyse_dprf=analyse, controle_dprf=controle,
    )
    assert any(c.statut is StatutControlePython.BLOQUANT for c in entree.controles_python)


def test_avertissements_et_informations_python_sont_convertis():
    controle = ResultatControleDPRF(
        nom_document="DPRF.xlsx",
        anomalies=(
            AnomalieDPRF("UNITE_MANQUANTE", GraviteControle.AVERTISSEMENT, "Unité absente."),
            AnomalieDPRF("ARTICLE_DUPLIQUE", GraviteControle.INFORMATION, "Article répété."),
        ),
    )
    entree = construire_entree_analyse(
        case_id="D-014", criticite=2, procedure_code="ACC", controle_dprf=controle,
    )
    assert entree.controles_python[0].statut is StatutControlePython.A_VERIFIER
    assert entree.controles_python[1].statut is StatutControlePython.OK


def test_codes_controles_repetes_recoivent_des_identifiants_uniques():
    controle = ResultatControleDPRF(
        nom_document="DPRF.xlsx",
        anomalies=(
            AnomalieDPRF("CODE_MANQUANT", GraviteControle.BLOQUANT, "Ligne 1.", ("1",)),
            AnomalieDPRF("CODE_MANQUANT", GraviteControle.BLOQUANT, "Ligne 2.", ("2",)),
        ),
    )
    entree = construire_entree_analyse(
        case_id="D-015", criticite=1, procedure_code="NORMALE", controle_dprf=controle,
    )
    codes = [c.code_regle for c in entree.controles_python]
    assert len(codes) == len(set(codes))


def test_rejette_criticite_cession():
    with pytest.raises(ValueError, match="criticités 1 à 5"):
        construire_entree_analyse(case_id="D-016", criticite=6, procedure_code="CESSION")


def test_rejette_criticite_et_procedure_incoherentes():
    with pytest.raises(ValueError, match="Incohérence"):
        construire_entree_analyse(case_id="D-017", criticite=3, procedure_code="ACC")


def test_rejette_documents_du_pipeline_dupliques():
    doc = DocumentPipeline("DOC-1", "a.pdf", "DEVIS", resultat_extraction())
    with pytest.raises(ValueError, match="uniques"):
        construire_entree_analyse(
            case_id="D-018", criticite=1, procedure_code="NORMALE", documents=(doc, doc),
        )


def test_rejette_type_document_pipeline_invalide():
    with pytest.raises(TypeError, match="DocumentPipeline"):
        construire_entree_analyse(
            case_id="D-019", criticite=1, procedure_code="NORMALE", documents=("doc",),
        )


def test_rejette_type_analyse_dprf_invalide():
    with pytest.raises(TypeError, match="AnalyseDPRF"):
        construire_entree_analyse(
            case_id="D-020", criticite=1, procedure_code="NORMALE", analyse_dprf="analyse",
        )


def test_rejette_type_controle_dprf_invalide():
    with pytest.raises(TypeError, match="ResultatControleDPRF"):
        construire_entree_analyse(
            case_id="D-021", criticite=1, procedure_code="NORMALE", controle_dprf="controle",
        )


def test_description_besoin_et_equipement_sont_conserves():
    entree = construire_entree_analyse(
        case_id="D-022", criticite=3, procedure_code="CONSULTATION",
        description_besoin="Remplacement préventif.", equipement="Convoyeur C-12",
    )
    assert entree.description_besoin == "Remplacement préventif."
    assert entree.equipement == "Convoyeur C-12"


def test_identifiant_synthetique_dprf_est_rendu_unique():
    entree = construire_entree_analyse(
        case_id="D-023", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-DPRF-STRUCTURE", "annexe.docx", "ANNEXE", resultat_extraction()),),
        analyse_dprf=analyse_dprf(),
    )
    ids = [document.id_document for document in entree.documents]
    assert len(ids) == len(set(ids))
    assert "DOC-DPRF-STRUCTURE-2" in ids


def test_refuse_plusieurs_sources_dprf_pour_une_seule_analyse_structuree():
    with pytest.raises(ValueError, match="Un seul document de type DPRF"):
        construire_entree_analyse(
            case_id="D-024", criticite=1, procedure_code="NORMALE",
            documents=(
                DocumentPipeline("DOC-DPRF-1", "a.xlsx", "DPRF", resultat_extraction()),
                DocumentPipeline("DOC-DPRF-2", "b.xlsx", "DPRF", resultat_extraction()),
            ),
            analyse_dprf=analyse_dprf(),
        )


def test_budget_total_limite_le_texte_et_marque_troncature():
    docs = (
        DocumentPipeline("DOC-1", "a.docx", "LETTRE", resultat_extraction("ABCDEFGHIJ")),
        DocumentPipeline("DOC-2", "b.docx", "DEVIS", ResultatExtraction("b.docx", ".docx", "KLMNOP")),
    )
    entree = construire_entree_analyse(
        case_id="D-025", criticite=1, procedure_code="NORMALE",
        documents=docs, limite_caracteres_total=8, limite_caracteres_par_document=8,
    )
    assert sum(len(doc.texte_extrait) for doc in entree.documents) == 8
    assert entree.documents[0].texte_extrait == "ABCDEFGH"
    assert entree.documents[1].texte_extrait == ""
    assert all(doc.etat_extraction is EtatExtraction.PARTIELLE for doc in entree.documents)


def test_budget_par_document_est_applique_independamment():
    entree = construire_entree_analyse(
        case_id="D-026", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-1", "a.docx", "LETTRE", resultat_extraction("ABCDEFGHIJ")),),
        limite_caracteres_total=100, limite_caracteres_par_document=5,
    )
    assert entree.documents[0].texte_extrait == "ABCDE"
    assert entree.documents[0].etat_extraction is EtatExtraction.PARTIELLE


@pytest.mark.parametrize("nom,valeur", [
    ("limite_caracteres_total", 0),
    ("limite_caracteres_par_document", -1),
    ("limite_caracteres_total", True),
])
def test_refuse_un_budget_caracteres_non_valide(nom, valeur):
    kwargs = {nom: valeur}
    with pytest.raises(ValueError, match=nom):
        construire_entree_analyse(
            case_id="D-027", criticite=1, procedure_code="NORMALE", **kwargs,
        )


def test_vue_dprf_est_prioritaire_dans_le_budget_total():
    entree = construire_entree_analyse(
        case_id="D-028", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-LETTRE", "lettre.docx", "LETTRE", resultat_extraction("L" * 20)),),
        analyse_dprf=analyse_dprf(),
        limite_caracteres_total=250,
        limite_caracteres_par_document=250,
    )
    assert entree.documents[0].type_document == "DPRF_STRUCTURE_DESCRIPTIVE"
    assert len(entree.documents[0].texte_extrait) == 250
    assert entree.documents[0].etat_extraction is EtatExtraction.PARTIELLE
    assert entree.documents[1].texte_extrait == ""


def test_pages_au_dela_du_texte_tronque_ne_sont_pas_annoncees():
    extraction = ResultatExtraction(
        nom_document="rapport.pdf", extension=".pdf",
        texte="[Page 1]\n" + ("A" * 100) + "\n[Page 2]\nDeuxième page",
        nombre_pages=2,
    )
    entree = construire_entree_analyse(
        case_id="D-029", criticite=1, procedure_code="NORMALE",
        documents=(DocumentPipeline("DOC-PDF", "rapport.pdf", "JUSTIFICATIF", extraction),),
        limite_caracteres_total=30,
        limite_caracteres_par_document=30,
    )
    assert entree.documents[0].pages_extraites == (1,)


def test_quantite_non_finie_est_exclue_des_lignes_ia():
    entree = construire_entree_analyse(
        case_id="D-030", criticite=1, procedure_code="NORMALE",
        analyse_dprf=analyse_dprf(ligne_dprf(quantite=Decimal("NaN"))),
    )
    assert entree.lignes_dprf == ()
    assert "Non renseignée ou non numérique" in entree.documents[0].texte_extrait
