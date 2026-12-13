"""Évaluation reproductible des sorties IA sur le jeu d'essai PDRC.

L'évaluateur compare les catégories attendues et les sources de preuve. Il ne
remplace pas la revue métier : la pertinence rédactionnelle et la justesse du
raisonnement restent aussi évaluées par une personne habilitée.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from approvisionnement.ia.analyse.contrats import (
    ResultatAnalyse,
    TypeSourcePreuve,
    valider_resultat_pour_dossier,
)
from .jeu_essai import CasEssai


def _normaliser_texte(texte: str) -> str:
    return " ".join(texte.casefold().split())


def _extrait_verifiable(preuve, cas: CasEssai) -> bool:
    """Vérifie que l'extrait cité apparaît réellement dans sa source déclarée."""
    extrait = _normaliser_texte(preuve.extrait)
    if not extrait:
        return False
    dossier = cas.entree
    if preuve.type_source is TypeSourcePreuve.DOCUMENT:
        source = next((d for d in dossier.documents if d.id_document == preuve.id_source), None)
        return source is not None and extrait in _normaliser_texte(source.texte_extrait)
    if preuve.type_source is TypeSourcePreuve.CONTROLE_PYTHON:
        source = next((c for c in dossier.controles_python if c.code_regle == preuve.id_source), None)
        return source is not None and extrait in _normaliser_texte(source.message)
    if preuve.type_source is TypeSourcePreuve.LIGNE_DPRF:
        source = next((l for l in dossier.lignes_dprf if l.numero_ligne == preuve.numero_ligne), None)
        if source is None:
            return False
        contenu = " | ".join(str(v) for v in (
            source.designation, source.code_oracle or "", source.code_sap or "",
            source.quantite if source.quantite is not None else "", source.unite or "",
        ))
        return extrait in _normaliser_texte(contenu)
    return False


@dataclass(frozen=True, slots=True)
class BilanEvaluation:
    nombre_cas: int
    nombre_cas_evalues: int
    vrais_positifs: int
    faux_positifs: int
    faux_negatifs: int
    statuts_corrects: int
    preuves_verifiables: int
    preuves_total: int
    cas_sans_constat_attendu: int
    cas_sans_fausse_alerte: int

    @property
    def precision(self) -> float:
        denominateur = self.vrais_positifs + self.faux_positifs
        return self.vrais_positifs / denominateur if denominateur else 1.0

    @property
    def rappel(self) -> float:
        denominateur = self.vrais_positifs + self.faux_negatifs
        return self.vrais_positifs / denominateur if denominateur else 1.0

    @property
    def f1(self) -> float:
        denominateur = self.precision + self.rappel
        return 2 * self.precision * self.rappel / denominateur if denominateur else 0.0

    @property
    def taux_statut_correct(self) -> float:
        return self.statuts_corrects / self.nombre_cas_evalues if self.nombre_cas_evalues else 0.0

    @property
    def taux_preuves_verifiables(self) -> float:
        return self.preuves_verifiables / self.preuves_total if self.preuves_total else 1.0

    @property
    def taux_sans_fausse_alerte(self) -> float:
        return self.cas_sans_fausse_alerte / self.cas_sans_constat_attendu if self.cas_sans_constat_attendu else 1.0

    def vers_dictionnaire(self) -> dict[str, int | float]:
        return {
            "nombre_cas": self.nombre_cas,
            "nombre_cas_evalues": self.nombre_cas_evalues,
            "vrais_positifs": self.vrais_positifs,
            "faux_positifs": self.faux_positifs,
            "faux_negatifs": self.faux_negatifs,
            "precision": round(self.precision, 4),
            "rappel": round(self.rappel, 4),
            "f1": round(self.f1, 4),
            "taux_statut_correct": round(self.taux_statut_correct, 4),
            "preuves_verifiables": self.preuves_verifiables,
            "preuves_total": self.preuves_total,
            "taux_preuves_verifiables": round(self.taux_preuves_verifiables, 4),
            "cas_sans_constat_attendu": self.cas_sans_constat_attendu,
            "cas_sans_fausse_alerte": self.cas_sans_fausse_alerte,
            "taux_sans_fausse_alerte": round(self.taux_sans_fausse_alerte, 4),
        }


def evaluer_jeu_essai(
    resultats: Mapping[str, ResultatAnalyse],
    cas_essai: Sequence[CasEssai],
) -> BilanEvaluation:
    """Compare des sorties IA aux attendus métier, dossier par dossier.

    Un constat est compté comme correctement détecté si sa catégorie correspond
    et si la même observation cite toutes les sources requises par l'attendu.
    Les preuves sont aussi contrôlées contre le texte réellement fourni.
    """
    ids_connus = {cas.case_id for cas in cas_essai}
    ids_inconnus = set(resultats) - ids_connus
    if ids_inconnus:
        raise ValueError(f"Résultats associés à des cas inconnus : {', '.join(sorted(ids_inconnus))}.")

    tp = fp = fn = statut_ok = preuves_ok = preuves_total = 0
    cas_sans_attendu = cas_sans_fausse_alerte = cas_evalues = 0

    for cas in cas_essai:
        resultat = resultats.get(cas.case_id)
        attendus = list(cas.attendus)
        if not attendus:
            cas_sans_attendu += 1
        if resultat is None:
            fn += len(attendus)
            continue

        valider_resultat_pour_dossier(resultat, cas.entree)
        cas_evalues += 1
        if resultat.statut is cas.statut_attendu:
            statut_ok += 1

        constats = list(resultat.constats)
        constats_non_associes = set(range(len(constats)))
        for attendu in attendus:
            sources_requises = set(attendu.preuves_requises)
            trouve = None
            for index in sorted(constats_non_associes):
                constat = constats[index]
                sources = {preuve.id_source for preuve in constat.preuves}
                if constat.categorie is attendu.categorie and sources_requises.issubset(sources):
                    trouve = index
                    break
            if trouve is None:
                fn += 1
            else:
                tp += 1
                constats_non_associes.remove(trouve)

        fp += len(constats_non_associes)
        for constat in constats:
            for preuve in constat.preuves:
                preuves_total += 1
                if _extrait_verifiable(preuve, cas):
                    preuves_ok += 1

        if not attendus and not constats:
            cas_sans_fausse_alerte += 1

    return BilanEvaluation(
        nombre_cas=len(cas_essai),
        nombre_cas_evalues=cas_evalues,
        vrais_positifs=tp,
        faux_positifs=fp,
        faux_negatifs=fn,
        statuts_corrects=statut_ok,
        preuves_verifiables=preuves_ok,
        preuves_total=preuves_total,
        cas_sans_constat_attendu=cas_sans_attendu,
        cas_sans_fausse_alerte=cas_sans_fausse_alerte,
    )
