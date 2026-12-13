"""Contrôles de conformité métier sur les données structurées d'un DPRF.

Le module applique des règles déterministes aux données produites par
:mod:`analyse_dprf`. Il ne remplace ni une validation humaine ni une analyse IA.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from typing import Iterable

from .analyse_dprf import AnalyseDPRF, LigneDPRF

TOLERANCE_MONTANT = Decimal("0.01")


class GraviteControle(str, Enum):
    """Niveau d'attention associé à une anomalie détectée."""

    BLOQUANT = "Bloquant"
    AVERTISSEMENT = "À vérifier"
    INFORMATION = "Information"


@dataclass(frozen=True)
class AnomalieDPRF:
    code: str
    gravite: GraviteControle
    message: str
    lignes: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResultatControleDPRF:
    nom_document: str
    anomalies: tuple[AnomalieDPRF, ...]

    @property
    def nombre_bloquants(self) -> int:
        return sum(a.gravite is GraviteControle.BLOQUANT for a in self.anomalies)

    @property
    def nombre_avertissements(self) -> int:
        return sum(a.gravite is GraviteControle.AVERTISSEMENT for a in self.anomalies)

    @property
    def nombre_informations(self) -> int:
        return sum(a.gravite is GraviteControle.INFORMATION for a in self.anomalies)

    @property
    def est_conforme(self) -> bool:
        """Vrai en l'absence d'anomalie bloquante ; les avertissements restent visibles."""
        return self.nombre_bloquants == 0

    @property
    def statut(self) -> str:
        if self.nombre_bloquants:
            return "Contrôle à corriger"
        if self.nombre_avertissements:
            return "Conforme avec points à vérifier"
        return "Contrôle satisfaisant"

    def vers_dictionnaires(self) -> list[dict[str, str]]:
        return [
            {
                "Code": a.code,
                "Niveau": a.gravite.value,
                "Constat": a.message,
                "Lignes concernées": ", ".join(a.lignes) if a.lignes else "—",
            }
            for a in self.anomalies
        ]


def _ajouter(
    anomalies: list[AnomalieDPRF],
    code: str,
    gravite: GraviteControle,
    message: str,
    lignes: Iterable[str] = (),
) -> None:
    anomalies.append(AnomalieDPRF(code, gravite, message, tuple(lignes)))


def controler_conformite_dprf(analyse: AnalyseDPRF) -> ResultatControleDPRF:
    """Contrôle les champs et cohérences exploitables dans une analyse DPRF.

    Les contrôles bloquants concernent les données indispensables à
    l'identification et au chiffrage des articles, ainsi que les écarts financiers
    avérés. Les doublons et informations absentes non déterminantes sont signalés
    pour examen, sans rejet automatique.
    """
    if not isinstance(analyse, AnalyseDPRF):
        raise TypeError("Un objet AnalyseDPRF est attendu.")

    anomalies: list[AnomalieDPRF] = []
    doublons: dict[tuple[str, str], list[str]] = {}

    for ligne in analyse.lignes:
        numero = str(ligne.numero)
        code_sap = ligne.code_sap.strip()
        code_oracle = ligne.code_oracle.strip()
        designation = ligne.designation.strip()

        if not code_sap:
            # Migration Oracle/SAP encore partielle : l'identification article
            # peut rester exploitable par désignation/référence technique.
            _ajouter(anomalies, "CODE_SAP_MANQUANT", GraviteControle.AVERTISSEMENT,
                     f"Ligne {numero} : code SAP absent ; migration/référentiel à compléter. Le calcul financier reste autorisé.", [numero])
        if not code_oracle:
            # L'absence du code Oracle reste visible, mais ne bloque pas le
            # calcul financier lorsque quantité, prix et valeur sont exploitables.
            _ajouter(anomalies, "CODE_ORACLE_MANQUANT", GraviteControle.AVERTISSEMENT,
                     f"Ligne {numero} : code Oracle absent ; à compléter ou justifier selon le référentiel article.", [numero])
        if not designation:
            _ajouter(anomalies, "DESIGNATION_MANQUANTE", GraviteControle.BLOQUANT,
                     f"Ligne {numero} : désignation de l'article absente.", [numero])
        if ligne.quantite <= 0:
            _ajouter(anomalies, "QUANTITE_NON_POSITIVE", GraviteControle.BLOQUANT,
                     f"Ligne {numero} : la quantité demandée doit être strictement positive.", [numero])
        if ligne.prix_estimatif < 0:
            _ajouter(anomalies, "PRIX_NEGATIF", GraviteControle.BLOQUANT,
                     f"Ligne {numero} : le prix estimatif est négatif.", [numero])
        elif ligne.prix_estimatif == 0:
            _ajouter(anomalies, "PRIX_NUL_A_VERIFIER", GraviteControle.AVERTISSEMENT,
                     f"Ligne {numero} : le prix estimatif est nul ou n'a pas été détecté.", [numero])
        if not ligne.unite.strip():
            _ajouter(anomalies, "UNITE_MANQUANTE", GraviteControle.AVERTISSEMENT,
                     f"Ligne {numero} : unité de mesure non renseignée.", [numero])
        if ligne.valeur_declaree is None:
            _ajouter(anomalies, "VALEUR_LIGNE_ABSENTE", GraviteControle.AVERTISSEMENT,
                     f"Ligne {numero} : valeur en MAD non renseignée ; la valeur calculée est utilisée.", [numero])
        elif ligne.prix_estimatif >= 0 and abs(
            ligne.valeur_declaree - (ligne.quantite * ligne.prix_estimatif)
        ) > TOLERANCE_MONTANT:
            _ajouter(anomalies, "ECART_VALEUR_LIGNE", GraviteControle.BLOQUANT,
                     f"Ligne {numero} : la valeur déclarée ne correspond pas à quantité × prix unitaire.", [numero])

        # Un même couple SAP/Oracle peut parfois apparaître plusieurs fois dans
        # le canevas ; il est donc signalé pour vérification, jamais rejeté seul.
        if code_sap and code_oracle:
            doublons.setdefault((code_sap, code_oracle), []).append(numero)

    for (code_sap, code_oracle), numeros in doublons.items():
        if len(numeros) > 1:
            _ajouter(
                anomalies,
                "ARTICLE_DUPLIQUE",
                GraviteControle.INFORMATION,
                f"Le couple SAP {code_sap} / Oracle {code_oracle} apparaît plusieurs fois ; vérifier qu'il ne s'agit pas d'une répétition involontaire.",
                numeros,
            )

    # Les avertissements issus de l'extraction révèlent aussi les lignes qui
    # n'ont pas pu devenir des lignes structurées (par exemple quantité absente).
    for avertissement in analyse.avertissements:
        texte = avertissement.lower()
        if "quantité demandée absente" in texte:
            # La quantité technique vaut zéro et est déjà contrôlée ci-dessus
            # par QUANTITE_NON_POSITIVE. Ne pas compter une seconde anomalie
            # bloquante pour le même défaut sur la même ligne.
            continue
        elif "prix et valeur sont absents" in texte:
            _ajouter(anomalies, "LIGNE_NON_CHIFFRABLE", GraviteControle.BLOQUANT,
                     avertissement)
        elif "valeur déclarée diffère" in texte:
            _ajouter(anomalies, "ECART_VALEUR_LIGNE", GraviteControle.BLOQUANT,
                     avertissement)
        elif "prix estimatif non détecté" in texte or "valeur calculée" in texte:
            _ajouter(anomalies, "DONNEE_FINANCIERE_A_VERIFIER", GraviteControle.AVERTISSEMENT,
                     avertissement)

    if analyse.montant_declare is None:
        _ajouter(anomalies, "TOTAL_DECLARE_ABSENT", GraviteControle.AVERTISSEMENT,
                 "Le montant total déclaré n'a pas été détecté ; le total recalculé nécessite une vérification.")
    elif analyse.ecart is not None and abs(analyse.ecart) > TOLERANCE_MONTANT:
        _ajouter(anomalies, "ECART_TOTAL", GraviteControle.BLOQUANT,
                 f"Le montant recalculé diffère du montant déclaré de {analyse.ecart:.2f} DH.")

    # Déduplique les constats identiques issus de l'analyse et du contrôle.
    uniques: dict[tuple[str, str, tuple[str, ...]], AnomalieDPRF] = {}
    for anomalie in anomalies:
        cle = (anomalie.code, anomalie.message, anomalie.lignes)
        uniques.setdefault(cle, anomalie)

    return ResultatControleDPRF(analyse.nom_document, tuple(uniques.values()))
