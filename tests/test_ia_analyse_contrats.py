from decimal import Decimal

import pytest

from approvisionnement.ia.analyse import (
    CategorieConstat,
    ConstatAnalyse,
    ControlePython,
    DocumentAnalyse,
    DossierAnalyseEntree,
    EtatExtraction,
    LigneDPRFAnalyse,
    NiveauAttention,
    PreuveAnalyse,
    ResultatAnalyse,
    StatutAnalyse,
    StatutControlePython,
    TypeSourcePreuve,
    dossier_vers_payload,
    resultat_depuis_payload,
    valider_resultat_pour_dossier,
)


def dossier_exemple():
    return DossierAnalyseEntree(
        case_id="PDRC-2026-0001",
        criticite=4,
        procedure_code="GRE_A_GRE",
        documents=(
            DocumentAnalyse(
                id_document="DOC-DPRF",
                nom_fichier="dprf.pdf",
                type_document="DPRF",
                texte_extrait="Article 1 : Roulement SKF 6205 ; quantité 2.",
                pages_extraites=(1, 2),
            ),
            DocumentAnalyse(
                id_document="DOC-DEVIS",
                nom_fichier="devis.pdf",
                type_document="DEVIS_FOURNISSEUR",
                texte_extrait="Roulement SKF 6205-2RS ; quantité 2.",
                pages_extraites=(1,),
            ),
        ),
        lignes_dprf=(
            LigneDPRFAnalyse(
                numero_ligne=1,
                designation="Roulement SKF 6205",
                code_oracle="20001234",
                code_sap="80001234",
                quantite="2",
                unite="UN",
            ),
        ),
        controles_python=(
            ControlePython(
                code_regle="DPRF_TOTAL_OK",
                statut=StatutControlePython.OK,
                message="Le total recalculé correspond au total déclaré.",
            ),
        ),
        description_besoin="Pièce destinée à un équipement de maintenance.",
        equipement="Pompe P-101",
    )


def constat_exemple():
    return ConstatAnalyse(
        categorie=CategorieConstat.DIFFERENCE_DESIGNATION,
        niveau_attention=NiveauAttention.VERIFICATION_REQUISE,
        titre="Désignation différente entre DPRF et devis",
        description="Le devis ajoute le suffixe 2RS à la référence présente dans le DPRF.",
        recommandation="Faire confirmer l'équivalence exacte par le préparateur avant poursuite.",
        preuves=(
            PreuveAnalyse(
                type_source=TypeSourcePreuve.DOCUMENT,
                id_source="DOC-DPRF",
                page=1,
                extrait="Roulement SKF 6205",
            ),
            PreuveAnalyse(
                type_source=TypeSourcePreuve.DOCUMENT,
                id_source="DOC-DEVIS",
                page=1,
                extrait="Roulement SKF 6205-2RS",
            ),
        ),
    )


def payload_resultat():
    return {
        "version_schema": "1.0",
        "case_id": "PDRC-2026-0001",
        "statut": "ANALYSE_COMPLETE",
        "resume": "Une différence de désignation mérite une vérification technique.",
        "constats": [
            {
                "categorie": "DIFFERENCE_DESIGNATION",
                "niveau_attention": "VERIFICATION_REQUISE",
                "titre": "Désignation différente entre DPRF et devis",
                "description": "Le devis ajoute le suffixe 2RS à la référence du DPRF.",
                "recommandation": "Faire confirmer l'équivalence par le préparateur.",
                "preuves": [
                    {
                        "type_source": "DOCUMENT",
                        "id_source": "DOC-DPRF",
                        "extrait": "Roulement SKF 6205",
                        "page": 1,
                        "numero_ligne": None,
                    },
                    {
                        "type_source": "DOCUMENT",
                        "id_source": "DOC-DEVIS",
                        "extrait": "Roulement SKF 6205-2RS",
                        "page": 1,
                        "numero_ligne": None,
                    },
                ],
            }
        ],
        "limites": ["L'équivalence technique ne peut pas être confirmée sur les seuls extraits."],
        "revue_humaine_requise": True,
    }


def test_construit_entree_avec_procedure_correcte():
    dossier = dossier_exemple()
    assert dossier.criticite == 4
    assert dossier.procedure_code == "GRE_A_GRE"
    assert len(dossier.documents) == 2


@pytest.mark.parametrize("criticite", [0, 6, 7, -1])
def test_refuse_criticites_hors_perimetre(criticite):
    with pytest.raises(ValueError, match="criticités 1 à 5"):
        DossierAnalyseEntree(case_id="X", criticite=criticite, procedure_code="NORMALE")


def test_refuse_cession_meme_si_procedure_code_correct():
    with pytest.raises(ValueError, match="criticités 1 à 5"):
        DossierAnalyseEntree(case_id="X", criticite=6, procedure_code="CESSION")


def test_refuse_mauvaise_correspondance_criticite_procedure():
    with pytest.raises(ValueError, match="Incohérence"):
        DossierAnalyseEntree(case_id="X", criticite=3, procedure_code="ACC")


def test_refuse_identifiants_documents_dupliques():
    doc = DocumentAnalyse("D1", "doc.pdf", "DPRF", "texte")
    with pytest.raises(ValueError, match="identifiants de documents"):
        DossierAnalyseEntree("X", 1, "NORMALE", documents=(doc, doc))


def test_document_complet_exige_du_texte():
    with pytest.raises(ValueError, match="doit contenir du texte"):
        DocumentAnalyse("D1", "doc.pdf", "DPRF", "", EtatExtraction.COMPLETE)


def test_document_illisible_ne_peut_pas_contenir_de_texte():
    with pytest.raises(ValueError, match="ne doit pas contenir"):
        DocumentAnalyse("D1", "doc.pdf", "DPRF", "texte", EtatExtraction.ILLISIBLE)


def test_document_partiel_peut_contenir_un_extrait():
    doc = DocumentAnalyse("D1", "doc.pdf", "DPRF", "quelques lignes", EtatExtraction.PARTIELLE)
    assert doc.etat_extraction is EtatExtraction.PARTIELLE


def test_pages_document_doit_etre_positives_et_uniques():
    with pytest.raises(ValueError, match="entiers positifs"):
        DocumentAnalyse("D1", "doc.pdf", "DPRF", "texte", pages_extraites=(0,))
    with pytest.raises(ValueError, match="deux fois"):
        DocumentAnalyse("D1", "doc.pdf", "DPRF", "texte", pages_extraites=(1, 1))


def test_quantite_ligne_dprf_est_normalisee_en_decimal():
    ligne = LigneDPRFAnalyse(1, "Joint", quantite="2.50")
    assert ligne.quantite == Decimal("2.50")


@pytest.mark.parametrize("quantite", ["abc", "-1", "NaN", "Infinity", 0])
def test_refuse_quantite_non_valide(quantite):
    with pytest.raises(ValueError):
        LigneDPRFAnalyse(1, "Joint", quantite=quantite)


def test_preuve_document_exige_un_extrait():
    with pytest.raises(ValueError, match="extrait"):
        PreuveAnalyse(TypeSourcePreuve.DOCUMENT, "D1", " ")


def test_preuve_ligne_dprf_exige_numero_de_ligne():
    with pytest.raises(ValueError, match="doit renseigner numero_ligne"):
        PreuveAnalyse(TypeSourcePreuve.LIGNE_DPRF, "1", "Désignation de la ligne")


def test_constat_exige_au_moins_une_preuve():
    with pytest.raises(ValueError, match="au moins une preuve"):
        ConstatAnalyse(
            CategorieConstat.AUTRE,
            NiveauAttention.INFORMATION,
            "Constat",
            "Description",
            "Recommandation",
            (),
        )


def test_resultat_ia_exige_revue_humaine():
    with pytest.raises(ValueError, match="revue humaine est obligatoire"):
        ResultatAnalyse("X", StatutAnalyse.ANALYSE_COMPLETE, "Analyse terminée", revue_humaine_requise=False)


def test_valide_preuves_et_case_id_du_resultat():
    dossier = dossier_exemple()
    resultat = ResultatAnalyse(
        case_id=dossier.case_id,
        statut=StatutAnalyse.ANALYSE_COMPLETE,
        resume="Une différence de désignation est à vérifier.",
        constats=(constat_exemple(),),
    )
    valider_resultat_pour_dossier(resultat, dossier)


def test_refuse_preuve_document_inexistante():
    dossier = dossier_exemple()
    constat = ConstatAnalyse(
        CategorieConstat.AUTRE,
        NiveauAttention.A_SURVEILLER,
        "Constat",
        "Description",
        "Recommandation",
        (PreuveAnalyse(TypeSourcePreuve.DOCUMENT, "DOC-INCONNU", "extrait"),),
    )
    resultat = ResultatAnalyse(dossier.case_id, StatutAnalyse.ANALYSE_COMPLETE, "Résumé", (constat,))
    with pytest.raises(ValueError, match="document 'DOC-INCONNU'"):
        valider_resultat_pour_dossier(resultat, dossier)


def test_refuse_page_absente_du_document_reference():
    dossier = dossier_exemple()
    constat = ConstatAnalyse(
        CategorieConstat.AUTRE,
        NiveauAttention.A_SURVEILLER,
        "Constat",
        "Description",
        "Recommandation",
        (PreuveAnalyse(TypeSourcePreuve.DOCUMENT, "DOC-DEVIS", "extrait", page=2),),
    )
    resultat = ResultatAnalyse(dossier.case_id, StatutAnalyse.ANALYSE_COMPLETE, "Résumé", (constat,))
    with pytest.raises(ValueError, match="n'appartient pas"):
        valider_resultat_pour_dossier(resultat, dossier)


def test_refuse_case_id_different():
    dossier = dossier_exemple()
    resultat = ResultatAnalyse("AUTRE", StatutAnalyse.ANALYSE_COMPLETE, "Résumé")
    with pytest.raises(ValueError, match="identifiant du dossier"):
        valider_resultat_pour_dossier(resultat, dossier)


def test_payload_entree_ne_contient_ni_chemin_disque_ni_fichier_binaire():
    payload = dossier_vers_payload(dossier_exemple())
    assert payload["case_id"] == "PDRC-2026-0001"
    assert "texte_extrait" in payload["documents"][0]
    assert "chemin" not in payload["documents"][0]
    assert "fichier_binaire" not in payload["documents"][0]
    assert payload["lignes_dprf"][0]["quantite"] == "2"
    assert "instructions_analyse" in payload


def test_parse_payload_ia_valide_et_rattache_au_dossier():
    dossier = dossier_exemple()
    resultat = resultat_depuis_payload(payload_resultat(), dossier)
    assert resultat.case_id == dossier.case_id
    assert len(resultat.constats) == 1
    assert resultat.revue_humaine_requise is True


def test_parse_payload_refuse_document_inconnu():
    dossier = dossier_exemple()
    payload = payload_resultat()
    payload["constats"][0]["preuves"][0]["id_source"] = "DOC-ABSENT"
    with pytest.raises(ValueError, match="document 'DOC-ABSENT'"):
        resultat_depuis_payload(payload, dossier)


def test_parse_payload_refuse_cle_inattendue():
    payload = payload_resultat()
    payload["conformite"] = "CONFORME"
    with pytest.raises(ValueError, match="Clés inattendues"):
        resultat_depuis_payload(payload, dossier_exemple())


def test_parse_payload_refuse_si_ia_tente_de_ne_pas_demander_de_revue_humaine():
    payload = payload_resultat()
    payload["revue_humaine_requise"] = False
    with pytest.raises(ValueError, match="revue humaine est obligatoire"):
        resultat_depuis_payload(payload, dossier_exemple())


def test_parse_payload_refuse_version_schema_inconnue():
    payload = payload_resultat()
    payload["version_schema"] = "9.9"
    with pytest.raises(ValueError, match="Version de schéma"):
        resultat_depuis_payload(payload, dossier_exemple())


def test_parse_payload_refuse_ligne_dprf_non_fournie():
    dossier = dossier_exemple()
    payload = payload_resultat()
    preuve = {
        "type_source": "LIGNE_DPRF",
        "id_source": "99",
        "extrait": "Ligne non fournie",
        "page": None,
        "numero_ligne": 99,
    }
    payload["constats"][0]["preuves"] = [preuve]
    with pytest.raises(ValueError, match="ligne DPRF '99'"):
        resultat_depuis_payload(payload, dossier)


def test_parse_payload_refuse_si_champ_constat_manquant():
    payload = payload_resultat()
    del payload["constats"][0]["recommandation"]
    with pytest.raises(ValueError, match="Clés manquantes"):
        resultat_depuis_payload(payload, dossier_exemple())


def test_valide_preuve_controle_python_fourni():
    dossier = dossier_exemple()
    constat = ConstatAnalyse(
        CategorieConstat.COHERENCE_DOCUMENTAIRE,
        NiveauAttention.INFORMATION,
        "Contrôle à prendre en compte",
        "Le contrôle Python fourni n'a pas relevé d'écart de total.",
        "Conserver ce résultat dans la synthèse du dossier.",
        (PreuveAnalyse(TypeSourcePreuve.CONTROLE_PYTHON, "DPRF_TOTAL_OK", "Le total recalculé correspond au total déclaré."),),
    )
    resultat = ResultatAnalyse(dossier.case_id, StatutAnalyse.ANALYSE_COMPLETE, "Résumé", (constat,))
    valider_resultat_pour_dossier(resultat, dossier)


def test_refuse_preuve_controle_python_inconnu():
    dossier = dossier_exemple()
    constat = ConstatAnalyse(
        CategorieConstat.AUTRE,
        NiveauAttention.A_SURVEILLER,
        "Contrôle absent",
        "Description",
        "Recommandation",
        (PreuveAnalyse(TypeSourcePreuve.CONTROLE_PYTHON, "REGLE_INCONNUE", "Extrait"),),
    )
    resultat = ResultatAnalyse(dossier.case_id, StatutAnalyse.ANALYSE_COMPLETE, "Résumé", (constat,))
    with pytest.raises(ValueError, match="contrôle Python 'REGLE_INCONNUE'"):
        valider_resultat_pour_dossier(resultat, dossier)


def test_valide_preuve_ligne_dprf_fournie():
    dossier = dossier_exemple()
    constat = ConstatAnalyse(
        CategorieConstat.DIFFERENCE_DESIGNATION,
        NiveauAttention.A_SURVEILLER,
        "Désignation à rapprocher",
        "La ligne DPRF fournit la désignation de référence.",
        "Comparer cette désignation avec celle du devis.",
        (PreuveAnalyse(TypeSourcePreuve.LIGNE_DPRF, "1", "Roulement SKF 6205", numero_ligne=1),),
    )
    resultat = ResultatAnalyse(dossier.case_id, StatutAnalyse.ANALYSE_COMPLETE, "Résumé", (constat,))
    valider_resultat_pour_dossier(resultat, dossier)


def test_refuse_preuve_ligne_dprf_inconnue():
    dossier = dossier_exemple()
    constat = ConstatAnalyse(
        CategorieConstat.AUTRE,
        NiveauAttention.A_SURVEILLER,
        "Ligne absente",
        "Description",
        "Recommandation",
        (PreuveAnalyse(TypeSourcePreuve.LIGNE_DPRF, "99", "Extrait", numero_ligne=99),),
    )
    resultat = ResultatAnalyse(dossier.case_id, StatutAnalyse.ANALYSE_COMPLETE, "Résumé", (constat,))
    with pytest.raises(ValueError, match="ligne DPRF '99'"):
        valider_resultat_pour_dossier(resultat, dossier)
