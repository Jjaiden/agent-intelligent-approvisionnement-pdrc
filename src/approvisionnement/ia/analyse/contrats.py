"""Contrats de données du module d'analyse intelligente des dossiers PDRC.

Ce module ne contacte aucun modèle d'IA et ne réalise aucune décision métier.
Il définit uniquement les données autorisées à entrer/sortir du futur service IA.
Compatible avec Python 3.10+ et la bibliothèque standard.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Optional


VERSION_SCHEMA = "1.0"

PROCEDURE_PAR_CRITICITE = {
    1: "NORMALE",
    2: "ACC",
    3: "CONSULTATION",
    4: "GRE_A_GRE",
    5: "AVENANT",
}


class EtatExtraction(str, Enum):
    COMPLETE = "COMPLETE"
    PARTIELLE = "PARTIELLE"
    ILLISIBLE = "ILLISIBLE"


class StatutControlePython(str, Enum):
    OK = "OK"
    ALERTE = "ALERTE"
    A_VERIFIER = "A_VERIFIER"
    BLOQUANT = "BLOQUANT"


class TypeSourcePreuve(str, Enum):
    DOCUMENT = "DOCUMENT"
    CONTROLE_PYTHON = "CONTROLE_PYTHON"
    LIGNE_DPRF = "LIGNE_DPRF"


class CategorieConstat(str, Enum):
    DIFFERENCE_DESIGNATION = "DIFFERENCE_DESIGNATION"
    COHERENCE_DOCUMENTAIRE = "COHERENCE_DOCUMENTAIRE"
    JUSTIFICATION = "JUSTIFICATION"
    INFORMATION_MANQUANTE = "INFORMATION_MANQUANTE"
    AMBIGUITE_TECHNIQUE = "AMBIGUITE_TECHNIQUE"
    AUTRE = "AUTRE"


class NiveauAttention(str, Enum):
    INFORMATION = "INFORMATION"
    A_SURVEILLER = "A_SURVEILLER"
    VERIFICATION_REQUISE = "VERIFICATION_REQUISE"


class StatutAnalyse(str, Enum):
    ANALYSE_COMPLETE = "ANALYSE_COMPLETE"
    ANALYSE_PARTIELLE = "ANALYSE_PARTIELLE"
    NON_CONCLUANTE = "NON_CONCLUANTE"


def _texte_obligatoire(valeur: str, nom: str) -> str:
    if not isinstance(valeur, str) or not valeur.strip():
        raise ValueError(f"'{nom}' doit être un texte non vide.")
    return valeur.strip()


def _decimal_positif_ou_nul(valeur: Decimal | int | str | None, nom: str) -> Decimal | None:
    if valeur is None:
        return None
    try:
        resultat = valeur if isinstance(valeur, Decimal) else Decimal(str(valeur))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"'{nom}' doit être un nombre décimal valide.") from exc
    if not resultat.is_finite() or resultat < 0:
        raise ValueError(f"'{nom}' doit être un nombre fini positif ou nul.")
    return resultat


@dataclass(frozen=True, slots=True)
class DocumentAnalyse:
    """Texte déjà extrait par le pipeline documentaire Python.

    Aucun chemin disque ni octet de fichier n'est transmis au module IA.
    """

    id_document: str
    nom_fichier: str
    type_document: str
    texte_extrait: str
    etat_extraction: EtatExtraction = EtatExtraction.COMPLETE
    pages_extraites: tuple[int, ...] = field(default_factory=tuple)
    limites_extraction: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "id_document", _texte_obligatoire(self.id_document, "id_document"))
        object.__setattr__(self, "nom_fichier", _texte_obligatoire(self.nom_fichier, "nom_fichier"))
        object.__setattr__(self, "type_document", _texte_obligatoire(self.type_document, "type_document"))
        if not isinstance(self.texte_extrait, str):
            raise ValueError("'texte_extrait' doit être une chaîne de caractères.")
        if not isinstance(self.etat_extraction, EtatExtraction):
            raise ValueError("'etat_extraction' doit être une valeur de EtatExtraction.")
        pages = tuple(self.pages_extraites)
        if any(not isinstance(p, int) or p < 1 for p in pages):
            raise ValueError("Les numéros de pages doivent être des entiers positifs (à partir de 1).")
        if len(set(pages)) != len(pages):
            raise ValueError("Une page ne peut pas apparaître deux fois dans 'pages_extraites'.")
        object.__setattr__(self, "pages_extraites", pages)
        limites = tuple(_texte_obligatoire(v, "limites_extraction") for v in self.limites_extraction)
        object.__setattr__(self, "limites_extraction", limites)
        if self.etat_extraction is EtatExtraction.COMPLETE and not self.texte_extrait.strip():
            raise ValueError("Un document marqué COMPLETE doit contenir du texte extrait.")
        if self.etat_extraction is EtatExtraction.ILLISIBLE and self.texte_extrait.strip():
            raise ValueError("Un document marqué ILLISIBLE ne doit pas contenir de texte exploitable.")


@dataclass(frozen=True, slots=True)
class LigneDPRFAnalyse:
    """Données descriptives utiles à la comparaison sémantique.

    Les calculs de montants restent exclusivement dans le moteur métier Python.
    """

    numero_ligne: int
    designation: str
    code_oracle: Optional[str] = None
    code_sap: Optional[str] = None
    quantite: Decimal | int | str | None = None
    unite: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.numero_ligne, int) or self.numero_ligne < 1:
            raise ValueError("'numero_ligne' doit être un entier supérieur ou égal à 1.")
        object.__setattr__(self, "designation", _texte_obligatoire(self.designation, "designation"))
        for nom in ("code_oracle", "code_sap", "unite"):
            valeur = getattr(self, nom)
            if valeur is not None:
                if not isinstance(valeur, str):
                    raise ValueError(f"'{nom}' doit être un texte ou None.")
                object.__setattr__(self, nom, valeur.strip() or None)
        object.__setattr__(self, "quantite", _decimal_positif_ou_nul(self.quantite, "quantite"))
        if self.quantite == Decimal("0"):
            raise ValueError("La quantité d'une ligne DPRF doit être strictement positive.")


@dataclass(frozen=True, slots=True)
class ControlePython:
    """Résultat d'un contrôle déterministe déjà exécuté par Python."""

    code_regle: str
    statut: StatutControlePython
    message: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "code_regle", _texte_obligatoire(self.code_regle, "code_regle"))
        object.__setattr__(self, "message", _texte_obligatoire(self.message, "message"))
        if not isinstance(self.statut, StatutControlePython):
            raise ValueError("'statut' doit être une valeur de StatutControlePython.")


@dataclass(frozen=True, slots=True)
class DossierAnalyseEntree:
    """Entrée contrôlée fournie au module IA pour un dossier d'achat (criticités 1 à 5)."""

    case_id: str
    criticite: int
    procedure_code: str
    documents: tuple[DocumentAnalyse, ...] = field(default_factory=tuple)
    lignes_dprf: tuple[LigneDPRFAnalyse, ...] = field(default_factory=tuple)
    controles_python: tuple[ControlePython, ...] = field(default_factory=tuple)
    description_besoin: Optional[str] = None
    equipement: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "case_id", _texte_obligatoire(self.case_id, "case_id"))
        if not isinstance(self.criticite, int) or isinstance(self.criticite, bool):
            raise ValueError("'criticite' doit être un entier compris entre 1 et 5.")
        if self.criticite not in PROCEDURE_PAR_CRITICITE:
            raise ValueError("Le module d'analyse documentaire ne traite que les criticités 1 à 5 ; la cession (6) est exclue.")
        procedure = _texte_obligatoire(self.procedure_code, "procedure_code").upper()
        attendue = PROCEDURE_PAR_CRITICITE[self.criticite]
        if procedure != attendue:
            raise ValueError(
                f"Incohérence entre criticité {self.criticite} et procédure '{procedure}' ; '{attendue}' est attendue."
            )
        object.__setattr__(self, "procedure_code", procedure)
        for nom in ("documents", "lignes_dprf", "controles_python"):
            valeurs = tuple(getattr(self, nom))
            object.__setattr__(self, nom, valeurs)
        if any(not isinstance(d, DocumentAnalyse) for d in self.documents):
            raise ValueError("'documents' doit contenir uniquement des DocumentAnalyse.")
        if any(not isinstance(l, LigneDPRFAnalyse) for l in self.lignes_dprf):
            raise ValueError("'lignes_dprf' doit contenir uniquement des LigneDPRFAnalyse.")
        if any(not isinstance(c, ControlePython) for c in self.controles_python):
            raise ValueError("'controles_python' doit contenir uniquement des ControlePython.")
        ids_docs = [d.id_document for d in self.documents]
        if len(ids_docs) != len(set(ids_docs)):
            raise ValueError("Les identifiants de documents doivent être uniques dans un dossier.")
        numeros_lignes = [l.numero_ligne for l in self.lignes_dprf]
        if len(numeros_lignes) != len(set(numeros_lignes)):
            raise ValueError("Les numéros de lignes DPRF doivent être uniques dans un dossier.")
        codes_regles = [c.code_regle for c in self.controles_python]
        if len(codes_regles) != len(set(codes_regles)):
            raise ValueError("Les codes de contrôles Python doivent être uniques dans un dossier.")
        for nom in ("description_besoin", "equipement"):
            valeur = getattr(self, nom)
            if valeur is not None:
                if not isinstance(valeur, str):
                    raise ValueError(f"'{nom}' doit être un texte ou None.")
                object.__setattr__(self, nom, valeur.strip() or None)


@dataclass(frozen=True, slots=True)
class PreuveAnalyse:
    """Référence vérifiable soutenant un constat produit par l'IA."""

    type_source: TypeSourcePreuve
    id_source: str
    extrait: str
    page: Optional[int] = None
    numero_ligne: Optional[int] = None

    def __post_init__(self) -> None:
        if not isinstance(self.type_source, TypeSourcePreuve):
            raise ValueError("'type_source' doit être une valeur de TypeSourcePreuve.")
        object.__setattr__(self, "id_source", _texte_obligatoire(self.id_source, "id_source"))
        object.__setattr__(self, "extrait", _texte_obligatoire(self.extrait, "extrait"))
        if self.page is not None and (not isinstance(self.page, int) or self.page < 1):
            raise ValueError("'page' doit être un entier positif ou None.")
        if self.numero_ligne is not None and (not isinstance(self.numero_ligne, int) or self.numero_ligne < 1):
            raise ValueError("'numero_ligne' doit être un entier positif ou None.")
        if self.type_source is TypeSourcePreuve.DOCUMENT and self.numero_ligne is not None:
            raise ValueError("Une preuve de type DOCUMENT ne doit pas renseigner numero_ligne.")
        if self.type_source is TypeSourcePreuve.LIGNE_DPRF and self.numero_ligne is None:
            raise ValueError("Une preuve de type LIGNE_DPRF doit renseigner numero_ligne.")
        if self.type_source is not TypeSourcePreuve.DOCUMENT and self.page is not None:
            raise ValueError("Le numéro de page est réservé aux preuves provenant d'un DOCUMENT.")


@dataclass(frozen=True, slots=True)
class ConstatAnalyse:
    categorie: CategorieConstat
    niveau_attention: NiveauAttention
    titre: str
    description: str
    recommandation: str
    preuves: tuple[PreuveAnalyse, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.categorie, CategorieConstat):
            raise ValueError("'categorie' doit être une valeur de CategorieConstat.")
        if not isinstance(self.niveau_attention, NiveauAttention):
            raise ValueError("'niveau_attention' doit être une valeur de NiveauAttention.")
        for nom in ("titre", "description", "recommandation"):
            object.__setattr__(self, nom, _texte_obligatoire(getattr(self, nom), nom))
        preuves = tuple(self.preuves)
        if not preuves or any(not isinstance(p, PreuveAnalyse) for p in preuves):
            raise ValueError("Chaque constat doit contenir au moins une preuve structurée.")
        object.__setattr__(self, "preuves", preuves)


@dataclass(frozen=True, slots=True)
class ResultatAnalyse:
    """Sortie du module IA. Elle ne contient aucune décision de conformité ou d'approbation."""

    case_id: str
    statut: StatutAnalyse
    resume: str
    constats: tuple[ConstatAnalyse, ...] = field(default_factory=tuple)
    limites: tuple[str, ...] = field(default_factory=tuple)
    revue_humaine_requise: bool = True
    version_schema: str = VERSION_SCHEMA

    def __post_init__(self) -> None:
        object.__setattr__(self, "case_id", _texte_obligatoire(self.case_id, "case_id"))
        if not isinstance(self.statut, StatutAnalyse):
            raise ValueError("'statut' doit être une valeur de StatutAnalyse.")
        object.__setattr__(self, "resume", _texte_obligatoire(self.resume, "resume"))
        constats = tuple(self.constats)
        if any(not isinstance(c, ConstatAnalyse) for c in constats):
            raise ValueError("'constats' doit contenir uniquement des ConstatAnalyse.")
        object.__setattr__(self, "constats", constats)
        limites = tuple(_texte_obligatoire(v, "limites") for v in self.limites)
        object.__setattr__(self, "limites", limites)
        if self.revue_humaine_requise is not True:
            raise ValueError("La revue humaine est obligatoire ; le module IA ne peut pas valider un dossier.")
        if self.version_schema != VERSION_SCHEMA:
            raise ValueError(f"Version de schéma non prise en charge : {self.version_schema!r}.")


def valider_resultat_pour_dossier(resultat: ResultatAnalyse, dossier: DossierAnalyseEntree) -> None:
    """Vérifie que les preuves renvoient à des éléments réellement fournis au modèle."""
    if resultat.case_id != dossier.case_id:
        raise ValueError("Le résultat d'analyse ne correspond pas à l'identifiant du dossier fourni.")

    documents = {d.id_document: d for d in dossier.documents}
    controles = {c.code_regle for c in dossier.controles_python}
    lignes = {l.numero_ligne for l in dossier.lignes_dprf}

    for constat in resultat.constats:
        for preuve in constat.preuves:
            if preuve.type_source is TypeSourcePreuve.DOCUMENT:
                document = documents.get(preuve.id_source)
                if document is None:
                    raise ValueError(f"Preuve inconnue : document '{preuve.id_source}'.")
                if preuve.page is not None and document.pages_extraites and preuve.page not in document.pages_extraites:
                    raise ValueError(
                        f"La page {preuve.page} n'appartient pas aux pages extraites du document '{preuve.id_source}'."
                    )
            elif preuve.type_source is TypeSourcePreuve.CONTROLE_PYTHON:
                if preuve.id_source not in controles:
                    raise ValueError(f"Preuve inconnue : contrôle Python '{preuve.id_source}'.")
            elif preuve.type_source is TypeSourcePreuve.LIGNE_DPRF:
                if preuve.numero_ligne not in lignes or preuve.id_source != str(preuve.numero_ligne):
                    raise ValueError(f"Preuve inconnue : ligne DPRF '{preuve.id_source}'.")
