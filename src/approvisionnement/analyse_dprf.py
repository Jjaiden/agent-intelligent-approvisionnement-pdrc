"""Extraction structurée et contrôle arithmétique d'un DPRF Excel.

Cette brique s'appuie sur les cellules du classeur : elle ne fait appel à
aucun modèle d'IA. Les montants sont manipulés avec Decimal.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from typing import Any

from openpyxl import load_workbook, Workbook

from .documents import FichierImporte


class StructureDPRFNonReconnue(ValueError):
    """Le classeur ne présente pas une structure DPRF exploitable."""


@dataclass(frozen=True)
class LigneDPRF:
    numero: str
    code_sap: str
    code_oracle: str
    designation: str
    reference_technique: str
    unite: str
    quantite: Decimal
    prix_estimatif: Decimal
    valeur_declaree: Decimal | None
    valeur_retenue: Decimal

    def vers_dictionnaire(self) -> dict[str, str]:
        return {
            "N°": self.numero,
            "Code SAP": self.code_sap,
            "Code Oracle": self.code_oracle,
            "Désignation": self.designation,
            "Référence technique": self.reference_technique,
            "Unité": self.unite,
            "Quantité": _decimal_texte(self.quantite),
            "Prix estimatif (DH)": _decimal_texte(self.prix_estimatif),
            "Valeur déclarée (DH)": "—" if self.valeur_declaree is None else _decimal_texte(self.valeur_declaree),
            "Valeur retenue (DH)": _decimal_texte(self.valeur_retenue),
        }


@dataclass(frozen=True)
class AnalyseDPRF:
    nom_document: str
    feuille: str
    lignes: tuple[LigneDPRF, ...]
    montant_calcule: Decimal
    montant_declare: Decimal | None
    ecart: Decimal | None
    montants_coherents: bool | None
    avertissements: tuple[str, ...] = ()

    @property
    def nombre_lignes(self) -> int:
        return len(self.lignes)

    def vers_dictionnaires(self) -> list[dict[str, str]]:
        return [ligne.vers_dictionnaire() for ligne in self.lignes]

    def resume(self) -> dict[str, str | int]:
        if self.montant_declare is None:
            statut = "Montant déclaré non détecté"
        elif self.montants_coherents:
            statut = "Montants concordants"
        else:
            statut = "Écart à vérifier"
        return {
            "Document": self.nom_document,
            "Feuille": self.feuille,
            "Nombre de lignes": self.nombre_lignes,
            "Montant recalculé (DH)": _decimal_texte(self.montant_calcule),
            "Montant déclaré (DH)": "Non détecté" if self.montant_declare is None else _decimal_texte(self.montant_declare),
            "Écart (DH)": "Non calculable" if self.ecart is None else _decimal_texte(self.ecart),
            "Contrôle": statut,
        }


def _normaliser(texte: object) -> str:
    valeur = "" if texte is None else str(texte)
    valeur = unicodedata.normalize("NFKD", valeur)
    valeur = "".join(c for c in valeur if not unicodedata.combining(c))
    valeur = valeur.lower().replace("\n", " ")
    valeur = re.sub(r"[^a-z0-9]+", " ", valeur)
    return " ".join(valeur.split())


def _texte_cellule(valeur: Any) -> str:
    if valeur is None:
        return ""
    if isinstance(valeur, float) and valeur.is_integer():
        return str(int(valeur))
    if isinstance(valeur, int):
        return str(valeur)
    return str(valeur).strip()


def _decimal_depuis_valeur(valeur: Any) -> Decimal | None:
    if valeur is None or isinstance(valeur, bool):
        return None
    if isinstance(valeur, Decimal):
        return valeur
    if isinstance(valeur, (int, float)):
        try:
            return Decimal(str(valeur))
        except InvalidOperation:
            return None

    texte = str(valeur).strip().replace("\u00a0", "").replace("\u202f", "")
    texte = texte.replace(" ", "").replace("DH", "").replace("dh", "")
    texte = re.sub(r"[^0-9,\.\-]", "", texte)
    if not texte or texte in {"-", ".", ","}:
        return None

    # Le dernier séparateur est considéré décimal lorsque virgule et point coexistent.
    if "," in texte and "." in texte:
        if texte.rfind(",") > texte.rfind("."):
            texte = texte.replace(".", "").replace(",", ".")
        else:
            texte = texte.replace(",", "")
    elif "," in texte:
        morceaux = texte.split(",")
        if len(morceaux) > 2:
            texte = "".join(morceaux[:-1]) + "." + morceaux[-1]
        else:
            texte = texte.replace(",", ".")
    elif texte.count(".") > 1:
        morceaux = texte.split(".")
        texte = "".join(morceaux[:-1]) + "." + morceaux[-1]
    try:
        return Decimal(texte)
    except InvalidOperation:
        return None


def _decimal_texte(valeur: Decimal) -> str:
    return format(valeur.quantize(Decimal("0.01")), "f")


def _champ_entete(texte: str) -> str | None:
    n = _normaliser(texte)
    if not n:
        return None
    if ("code" in n and "sap" in n) or n in {"sap", "code sap"}:
        return "sap"
    if ("code" in n and "oracle" in n) or n in {"oracle", "code oracle"}:
        return "oracle"
    if "designation" in n or n in {"desig", "description article"}:
        return "designation"
    if "quantite demandee" in n or "qte demandee" in n or n == "quantite":
        return "quantite"
    if "prix estimatif" in n or "prix unitaire" in n:
        return "prix"
    if "valeur" in n and ("mad" in n or "dh" in n or "montant" in n):
        return "valeur"
    if "reference" in n or "descriptif technique" in n:
        return "reference"
    if n in {"unite", "unite de mesure", "u m"}:
        return "unite"
    if n in {"n", "no", "numero", "n article", "n ligne"}:
        return "numero"
    return None


def _trouver_entete(feuille) -> tuple[int, dict[str, int]]:
    champs_requis = {"designation", "quantite", "prix", "valeur"}
    limite = min(feuille.max_row, 100)

    # Premier essai : ligne d'entête unique (cas courant du canevas DPRF).
    for no_ligne in range(1, limite + 1):
        mapping: dict[str, int] = {}
        for col in range(1, feuille.max_column + 1):
            champ = _champ_entete(_texte_cellule(feuille.cell(no_ligne, col).value))
            if champ and champ not in mapping:
                mapping[champ] = col
        if champs_requis.issubset(mapping):
            return no_ligne, mapping

    # Second essai : entêtes réparties sur deux lignes (ex. « Quantité » / « demandée »).
    for no_ligne in range(1, limite):
        mapping = {}
        for col in range(1, feuille.max_column + 1):
            valeurs = [
                _texte_cellule(feuille.cell(no_ligne, col).value),
                _texte_cellule(feuille.cell(no_ligne + 1, col).value),
            ]
            combine = " ".join(v for v in valeurs if v)
            champ = _champ_entete(combine)
            if champ and champ not in mapping:
                mapping[champ] = col
        if champs_requis.issubset(mapping):
            return no_ligne + 1, mapping

    raise StructureDPRFNonReconnue(
        "Les colonnes nécessaires du DPRF n'ont pas été reconnues. "
        "Vérifiez la présence de la désignation, de la quantité, du prix estimatif "
        "et de la valeur en MAD. Les codes SAP et Oracle sont facultatifs pendant la migration."
    )


def _valeur_colonne(feuille, no_ligne: int, mapping: dict[str, int], nom: str) -> Any:
    col = mapping.get(nom)
    return None if col is None else feuille.cell(no_ligne, col).value


def _trouver_montant_declare(feuille, colonne_valeur: int) -> Decimal | None:
    for no_ligne in range(1, feuille.max_row + 1):
        valeurs = [feuille.cell(no_ligne, col).value for col in range(1, feuille.max_column + 1)]
        indice_label = next(
            (i for i, valeur in enumerate(valeurs) if "montant total" in _normaliser(valeur) or "montant global" in _normaliser(valeur)),
            None,
        )
        if indice_label is None:
            continue
        # Priorité à la colonne « Valeur en MAD », puis aux cellules à droite du libellé.
        candidate = _decimal_depuis_valeur(valeurs[colonne_valeur - 1]) if colonne_valeur - 1 < len(valeurs) else None
        if candidate is not None:
            return candidate
        for valeur in valeurs[indice_label + 1:]:
            candidate = _decimal_depuis_valeur(valeur)
            if candidate is not None:
                return candidate
    return None


def _ouvrir_classeur_dprf(fichier: FichierImporte):
    """Ouvre un XLSX ou convertit les valeurs d'un ancien XLS vers un classeur mémoire."""
    extension = fichier.extension.lower()
    if extension == ".xlsx":
        return load_workbook(BytesIO(fichier.contenu), read_only=False, data_only=True)
    if extension != ".xls":
        raise ValueError("Le DPRF doit être fourni au format XLS ou XLSX.")
    try:
        import xlrd
        source = xlrd.open_workbook(file_contents=fichier.contenu, on_demand=True)
        cible = Workbook()
        cible.remove(cible.active)
        for index in range(source.nsheets):
            feuille_source = source.sheet_by_index(index)
            feuille_cible = cible.create_sheet(feuille_source.name[:31] or f"Feuille{index + 1}")
            for row_idx in range(feuille_source.nrows):
                for col_idx in range(feuille_source.ncols):
                    cell = feuille_source.cell(row_idx, col_idx)
                    value = cell.value
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        value = xlrd.xldate.xldate_as_datetime(value, source.datemode)
                    elif cell.ctype == xlrd.XL_CELL_ERROR:
                        value = None
                    feuille_cible.cell(row=row_idx + 1, column=col_idx + 1, value=value)
        source.release_resources()
        return cible
    except Exception as exc:
        raise ValueError(f"Impossible d'ouvrir ou de convertir le DPRF XLS « {fichier.nom} » : {exc}") from exc


def analyser_dprf_excel(fichier: FichierImporte) -> AnalyseDPRF:
    """Extrait les lignes et calcule le montant d'un DPRF Excel (.xls ou .xlsx)."""
    if not isinstance(fichier, FichierImporte):
        raise TypeError("Un objet FichierImporte est attendu.")
    if fichier.extension.lower() not in {".xlsx", ".xls"}:
        raise ValueError("L'analyse structurée du DPRF est disponible pour les fichiers .xlsx ou .xls.")

    try:
        classeur = _ouvrir_classeur_dprf(fichier)
    except Exception as exc:
        raise ValueError(f"Impossible d'ouvrir le DPRF Excel « {fichier.nom} » : {exc}") from exc

    avertissements: list[str] = []
    choix: tuple[str, int, dict[str, int]] | None = None
    try:
        for feuille in classeur.worksheets:
            try:
                ligne_entete, mapping = _trouver_entete(feuille)
                choix = (feuille.title, ligne_entete, mapping)
                break
            except StructureDPRFNonReconnue:
                continue

        if choix is None:
            raise StructureDPRFNonReconnue(
                "Aucune feuille ne contient une structure DPRF reconnaissable."
            )

        nom_feuille, ligne_entete, mapping = choix
        feuille = classeur[nom_feuille]
        lignes: list[LigneDPRF] = []

        for no_ligne in range(ligne_entete + 1, feuille.max_row + 1):
            designation = _texte_cellule(_valeur_colonne(feuille, no_ligne, mapping, "designation"))
            code_sap = _texte_cellule(_valeur_colonne(feuille, no_ligne, mapping, "sap"))
            code_oracle = _texte_cellule(_valeur_colonne(feuille, no_ligne, mapping, "oracle"))
            quantite = _decimal_depuis_valeur(_valeur_colonne(feuille, no_ligne, mapping, "quantite"))
            prix = _decimal_depuis_valeur(_valeur_colonne(feuille, no_ligne, mapping, "prix"))
            valeur = _decimal_depuis_valeur(_valeur_colonne(feuille, no_ligne, mapping, "valeur"))

            # Ignore les lignes vides, les commentaires et la ligne de total.
            if not (designation or code_sap or code_oracle):
                continue
            quantite_absente = quantite is None
            if quantite_absente:
                # Conserver les lignes article incomplètes pour le contrôle métier.
                # Zéro est un marqueur technique, jamais une quantité imputée.
                designation_norm = _normaliser(designation)
                lignes_non_article = (
                    designation_norm.startswith("observation")
                    or designation_norm.startswith("justification")
                    or designation_norm.startswith("service demandeur")
                    or designation_norm.startswith("visa")
                )
                if not (code_sap or code_oracle or (designation and not lignes_non_article)):
                    continue
                avertissements.append(
                    f"Ligne Excel {no_ligne} : quantité demandée absente ou non numérique."
                )
                quantite = Decimal("0")
                prix = prix if prix is not None else Decimal("0")
                valeur_retenue = Decimal("0")
            else:
                if prix is None and valeur is None:
                    avertissements.append(f"Ligne Excel {no_ligne} ignorée : prix et valeur sont absents ou non numériques.")
                    continue
                if prix is None:
                    prix = Decimal("0")
                    valeur_retenue = valeur if valeur is not None else Decimal("0")
                    avertissements.append(
                        f"Ligne Excel {no_ligne} : prix estimatif non détecté ; la valeur déclarée est conservée pour le total."
                    )
                else:
                    valeur_retenue = quantite * prix
                    if valeur is None:
                        avertissements.append(
                            f"Ligne Excel {no_ligne} : valeur calculée à partir de la quantité et du prix unitaire."
                        )
                    elif abs(valeur_retenue - valeur) > Decimal("0.01"):
                        avertissements.append(
                            f"Ligne Excel {no_ligne} : la valeur déclarée diffère de quantité × prix unitaire."
                        )

            numero = _texte_cellule(_valeur_colonne(feuille, no_ligne, mapping, "numero")) or str(len(lignes) + 1)
            reference = _texte_cellule(_valeur_colonne(feuille, no_ligne, mapping, "reference"))
            unite = _texte_cellule(_valeur_colonne(feuille, no_ligne, mapping, "unite"))
            lignes.append(
                LigneDPRF(
                    numero=numero,
                    code_sap=code_sap,
                    code_oracle=code_oracle,
                    designation=designation,
                    reference_technique=reference,
                    unite=unite,
                    quantite=quantite,
                    prix_estimatif=prix,
                    valeur_declaree=valeur,
                    valeur_retenue=valeur_retenue,
                )
            )

        if not lignes:
            raise StructureDPRFNonReconnue("Aucune ligne d'article exploitable n'a été trouvée dans le DPRF.")

        montant_calcule = sum((ligne.valeur_retenue for ligne in lignes), Decimal("0"))
        colonne_valeur = mapping["valeur"]
        montant_declare = _trouver_montant_declare(feuille, colonne_valeur)
        ecart = None if montant_declare is None else montant_calcule - montant_declare
        coherent = None if ecart is None else abs(ecart) <= Decimal("0.01")
        if montant_declare is None:
            avertissements.append("Le montant total déclaré n'a pas été détecté dans le classeur.")
        elif not coherent:
            avertissements.append("Le montant recalculé ne concorde pas avec le montant total déclaré. Une vérification est requise.")

        return AnalyseDPRF(
            nom_document=fichier.nom,
            feuille=nom_feuille,
            lignes=tuple(lignes),
            montant_calcule=montant_calcule,
            montant_declare=montant_declare,
            ecart=ecart,
            montants_coherents=coherent,
            avertissements=tuple(dict.fromkeys(avertissements)),
        )
    finally:
        classeur.close()
