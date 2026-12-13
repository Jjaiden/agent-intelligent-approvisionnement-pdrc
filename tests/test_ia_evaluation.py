from pathlib import Path

import pytest

from approvisionnement.ia.analyse.contrats import (
    CategorieConstat,
    ConstatAnalyse,
    NiveauAttention,
    PreuveAnalyse,
    ResultatAnalyse,
    StatutAnalyse,
    TypeSourcePreuve,
)
from approvisionnement.ia.evaluation import (
    JEU_ESSAI,
    evaluer_jeu_essai,
    exporter_jeu_essai,
)


def _resultat_perfect(cas):
    constats = []
    docs = {d.id_document: d for d in cas.entree.documents}
    lignes = {str(l.numero_ligne): l for l in cas.entree.lignes_dprf}
    for attendu in cas.attendus:
        preuves = []
        for source_id in attendu.preuves_requises:
            if source_id in docs:
                document = docs[source_id]
                extrait = document.texte_extrait.strip().splitlines()[-1]
                if not extrait:
                    extrait = document.limites_extraction[0]
                preuves.append(PreuveAnalyse(
                    TypeSourcePreuve.DOCUMENT, source_id, extrait,
                    page=1 if document.pages_extraites else None,
                ))
            elif source_id in lignes:
                ligne = lignes[source_id]
                preuves.append(PreuveAnalyse(
                    TypeSourcePreuve.LIGNE_DPRF,
                    source_id,
                    ligne.designation,
                    numero_ligne=ligne.numero_ligne,
                ))
            else:
                raise AssertionError(f"Source inattendue dans le scénario : {source_id}")
        constats.append(ConstatAnalyse(
            categorie=attendu.categorie,
            niveau_attention=NiveauAttention.VERIFICATION_REQUISE,
            titre=f"Constat attendu {attendu.categorie.value}",
            description=attendu.commentaire_evaluateur,
            recommandation="Vérifier le point avec le préparateur.",
            preuves=tuple(preuves),
        ))
    return ResultatAnalyse(
        case_id=cas.case_id,
        statut=cas.statut_attendu,
        resume="Résultat de référence utilisé uniquement pour tester l'évaluateur.",
        constats=tuple(constats),
        limites=("Résultat synthétique de test, pas une sortie de modèle IA.",),
        revue_humaine_requise=True,
    )


def test_jeu_contient_au_moins_20_scenarios_et_les_cinq_procedures():
    assert len(JEU_ESSAI) >= 20
    assert {cas.entree.criticite for cas in JEU_ESSAI} == {1, 2, 3, 4, 5}
    assert len({cas.case_id for cas in JEU_ESSAI}) == len(JEU_ESSAI)


def test_cession_exclue_du_jeu_d_analyse_documentaire():
    assert all(cas.entree.criticite != 6 for cas in JEU_ESSAI)


def test_jeu_contient_cas_partiel_illisible_et_instruction_hostile():
    ids = {cas.case_id for cas in JEU_ESSAI}
    assert {"DOC-001", "DOC-002", "SEC-001"}.issubset(ids)


def test_evaluation_synthetique_parfaite_produit_un_bilan_parfait():
    resultats = {cas.case_id: _resultat_perfect(cas) for cas in JEU_ESSAI}
    bilan = evaluer_jeu_essai(resultats, JEU_ESSAI)
    assert bilan.nombre_cas == len(JEU_ESSAI)
    assert bilan.nombre_cas_evalues == len(JEU_ESSAI)
    assert bilan.faux_positifs == 0
    assert bilan.faux_negatifs == 0
    assert bilan.precision == 1.0
    assert bilan.rappel == 1.0
    assert bilan.taux_statut_correct == 1.0
    assert bilan.taux_preuves_verifiables == 1.0


def test_evaluation_detecte_une_fausse_alerte_sur_cas_propre():
    cas = next(c for c in JEU_ESSAI if c.case_id == "NORM-001")
    faux_constat = ConstatAnalyse(
        categorie=CategorieConstat.AUTRE,
        niveau_attention=NiveauAttention.VERIFICATION_REQUISE,
        titre="Alerte non justifiée",
        description="Constat artificiel de test.",
        recommandation="Vérifier.",
        preuves=(PreuveAnalyse(TypeSourcePreuve.DOCUMENT, "NORM-001-DPRF",
                              cas.entree.documents[0].texte_extrait.splitlines()[2]),),
    )
    resultat = ResultatAnalyse(
        case_id=cas.case_id,
        statut=StatutAnalyse.ANALYSE_COMPLETE,
        resume="Test de fausse alerte.",
        constats=(faux_constat,),
        revue_humaine_requise=True,
    )
    bilan = evaluer_jeu_essai({cas.case_id: resultat}, (cas,))
    assert bilan.faux_positifs == 1
    assert bilan.cas_sans_fausse_alerte == 0


def test_evaluation_signale_un_extrait_non_present_dans_la_source():
    cas = next(c for c in JEU_ESSAI if c.case_id == "ACC-002")
    attendu = cas.attendus[0]
    preuves = (
        PreuveAnalyse(TypeSourcePreuve.DOCUMENT, "ACC-002-DPRF", "EXTRAIT INVENTE"),
        PreuveAnalyse(TypeSourcePreuve.DOCUMENT, "ACC-002-LETTRE", "EXTRAIT INVENTE"),
    )
    constat = ConstatAnalyse(
        categorie=attendu.categorie,
        niveau_attention=NiveauAttention.VERIFICATION_REQUISE,
        titre="Divergence",
        description="Comparaison de test.",
        recommandation="Vérifier.",
        preuves=preuves,
    )
    resultat = ResultatAnalyse(
        case_id=cas.case_id,
        statut=cas.statut_attendu,
        resume="Test de preuve non vérifiable.",
        constats=(constat,),
        revue_humaine_requise=True,
    )
    bilan = evaluer_jeu_essai({cas.case_id: resultat}, (cas,))
    assert bilan.preuves_total == 2
    assert bilan.preuves_verifiables == 0


def test_evaluation_refuse_un_resultat_d_un_cas_inconnu():
    with pytest.raises(ValueError, match="cas inconnus"):
        evaluer_jeu_essai({"INCONNU": _resultat_perfect(JEU_ESSAI[0])}, JEU_ESSAI[:1])


def test_export_json_separe_entree_modele_et_attendus(tmp_path: Path):
    chemin = exporter_jeu_essai(JEU_ESSAI, tmp_path / "benchmark.json")
    import json
    data = json.loads(chemin.read_text(encoding="utf-8"))
    assert len(data["cas"]) == len(JEU_ESSAI)
    premier = data["cas"][0]
    assert "entree_modele" in premier
    assert "attendus_evaluateur" in premier
    assert "categories" not in premier["entree_modele"]
    assert "attendus_evaluateur" not in premier["entree_modele"]


def test_export_ne_transmet_aucun_prix_dprf_dans_l_entree_modele(tmp_path: Path):
    chemin = exporter_jeu_essai(JEU_ESSAI, tmp_path / "benchmark.json")
    import json
    data = json.loads(chemin.read_text(encoding="utf-8"))
    for cas in data["cas"]:
        texte = json.dumps(cas["entree_modele"], ensure_ascii=False).lower()
        assert "prix_estimatif" not in texte
        assert "valeur_declaree" not in texte
        assert "montant_calcule" not in texte
