"""Import et recherche des stocks fournis par exports CSV des mines partenaires."""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .mines import obtenir_mine


def _normaliser(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.strip().casefold().replace("é","e").replace("è","e")).strip("_")


def lire_stock_csv(contenu: bytes | str) -> tuple[list[dict[str, Any]], str]:
    if isinstance(contenu, bytes):
        try: texte=contenu.decode("utf-8-sig")
        except UnicodeDecodeError: texte=contenu.decode("cp1252")
    else: texte=contenu
    try: dialect=csv.Sniffer().sniff(texte[:4096],delimiters=";,\t")
    except csv.Error: dialect=csv.excel
    reader=csv.DictReader(io.StringIO(texte),dialect=dialect)
    if not reader.fieldnames: raise ValueError("Le CSV de stock ne contient pas d'en-têtes.")
    cols={_normaliser(x):x for x in reader.fieldnames}
    aliases={"mine":("mine","mine_code","site"),"code_article":("code_article","article","reference"),
             "designation":("designation","description"),"quantite":("quantite","qte","stock"),
             "code_oracle":("code_oracle",),"code_sap":("code_sap",),"unite":("unite",),"date_stock":("date_stock","date")}
    selected={k:next((cols[a] for a in aa if a in cols),None) for k,aa in aliases.items()}
    for k in ("mine","code_article","designation","quantite"):
        if not selected[k]: raise ValueError(f"Colonne obligatoire absente du stock : {k}.")
    result=[]; errors=[]
    for n,row in enumerate(reader,start=2):
        if not any(str(x or "").strip() for x in row.values()): continue
        try:
            mine=obtenir_mine(str(row[selected["mine"]]))
            code=str(row[selected["code_article"]] or "").strip()
            designation=str(row[selected["designation"]] or "").strip()
            qty=Decimal(str(row[selected["quantite"]]).replace(" ","").replace(",","."))
            if not code or not designation: raise ValueError("code article et désignation sont obligatoires")
            if not qty.is_finite() or qty<0: raise ValueError("quantité non valide")
            result.append({"mine_code":mine.code,"mine_name":mine.nom,"code_article":code,
                           "code_oracle":str(row.get(selected["code_oracle"]) or "").strip() if selected["code_oracle"] else "",
                           "code_sap":str(row.get(selected["code_sap"]) or "").strip() if selected["code_sap"] else "",
                           "designation":designation,"quantite":float(qty),
                           "unite":str(row.get(selected["unite"]) or "Pce").strip() if selected["unite"] else "Pce",
                           "date_stock":str(row.get(selected["date_stock"]) or "").strip() if selected["date_stock"] else ""})
        except Exception as exc: errors.append(f"Ligne {n}: {exc}")
    if errors: raise ValueError(f"Import refusé ({len(errors)} ligne(s) invalide(s)) : " + " ; ".join(errors[:8]))
    if not result: raise ValueError("Le fichier ne contient aucune ligne de stock exploitable.")
    mines={r["mine_code"] for r in result}
    if len(mines)!=1: raise ValueError("Un fichier doit contenir le stock d'une seule mine. Importer chaque mine séparément.")
    return result,next(iter(mines))
