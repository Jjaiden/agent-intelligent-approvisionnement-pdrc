"""Persistance SQLite du prototype PDRC : dossiers, événements, contacts, stocks, courriels et analyses IA.

Le stockage reste local au prototype. Les pièces jointes binaires restent dans le dossier de travail / outbox ; leurs noms et empreintes
peuvent être journalisés pour la traçabilité.
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping


def _maintenant() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str, separators=(",", ":"))


class PDRCStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        racine = Path(__file__).resolve().parents[2]
        valeur = db_path or os.getenv("PDRC_DB_PATH") or (racine / "data" / "pdrc_prototype.sqlite3")
        self.db_path = Path(valeur).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialiser()

    def _connexion(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path, timeout=20)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = WAL")
        return con

    @contextmanager
    def _db(self):
        con = self._connexion()
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def initialiser(self) -> None:
        with self._db() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    mine_code TEXT NOT NULL DEFAULT 'SID',
                    mine_name TEXT NOT NULL DEFAULT 'Sidi Chennane',
                    criticite INTEGER NOT NULL,
                    procedure_code TEXT NOT NULL,
                    statut TEXT NOT NULL,
                    montant_global TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL DEFAULT 'application',
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_case ON events(case_id, created_at);
                CREATE TABLE IF NOT EXISTS app_settings (
                    setting_key TEXT PRIMARY KEY,
                    setting_value TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS mine_contacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mine_code TEXT NOT NULL,
                    mine_name TEXT NOT NULL,
                    nom TEXT NOT NULL,
                    fonction TEXT NOT NULL,
                    email TEXT NOT NULL,
                    telephone TEXT NOT NULL DEFAULT '',
                    actif INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    UNIQUE(mine_code, email, fonction)
                );
                CREATE TABLE IF NOT EXISTS stock_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mine_code TEXT NOT NULL,
                    mine_name TEXT NOT NULL,
                    code_article TEXT NOT NULL,
                    code_oracle TEXT NOT NULL DEFAULT '',
                    code_sap TEXT NOT NULL DEFAULT '',
                    designation TEXT NOT NULL,
                    quantite REAL NOT NULL,
                    unite TEXT NOT NULL DEFAULT 'Pce',
                    date_stock TEXT NOT NULL DEFAULT '',
                    imported_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_stock_codes ON stock_records(code_article, code_sap, code_oracle);
                CREATE TABLE IF NOT EXISTS mail_messages (
                    message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    destinataire TEXT NOT NULL,
                    sujet TEXT NOT NULL,
                    corps TEXT NOT NULL,
                    statut TEXT NOT NULL,
                    provider_id TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ai_analyses (
                    analysis_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    case_id TEXT NOT NULL,
                    fournisseur TEXT NOT NULL,
                    modele TEXT NOT NULL,
                    prompt_version TEXT NOT NULL,
                    resultat_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def save_case(self, *, case_id: str, mine_code: str, mine_name: str,
                  criticite: int, procedure_code: str, statut: str,
                  montant_global: str | None = None, payload: Mapping[str, Any] | None = None,
                  actor: str = "application") -> None:
        now = _maintenant()
        data = dict(payload or {})
        with self._db() as con:
            before = con.execute("SELECT statut FROM cases WHERE case_id=?", (case_id,)).fetchone()
            con.execute(
                """INSERT INTO cases(case_id,mine_code,mine_name,criticite,procedure_code,statut,
                   montant_global,payload_json,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(case_id) DO UPDATE SET mine_code=excluded.mine_code,
                   mine_name=excluded.mine_name, criticite=excluded.criticite,
                   procedure_code=excluded.procedure_code, statut=excluded.statut,
                   montant_global=excluded.montant_global,payload_json=excluded.payload_json,
                   updated_at=excluded.updated_at""",
                (case_id, mine_code, mine_name, criticite, procedure_code, statut,
                 montant_global, _json(data), now, now),
            )
            previous = before["statut"] if before else None
            if previous != statut:
                con.execute(
                    "INSERT INTO events(case_id,event_type,actor,detail_json,created_at) VALUES(?,?,?,?,?)",
                    (case_id, "CHANGEMENT_STATUT", actor,
                     _json({"ancien_statut": previous, "nouveau_statut": statut}), now),
                )

    def add_event(self, case_id: str, event_type: str, detail: Mapping[str, Any] | None = None,
                  actor: str = "application") -> None:
        with self._db() as con:
            con.execute(
                "INSERT INTO events(case_id,event_type,actor,detail_json,created_at) VALUES(?,?,?,?,?)",
                (case_id, event_type, actor, _json(dict(detail or {})), _maintenant()),
            )

    def list_cases(self, limit: int = 500) -> list[dict[str, Any]]:
        with self._db() as con:
            rows = con.execute("SELECT * FROM cases ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try: item["payload"] = json.loads(item.pop("payload_json"))
            except (ValueError, TypeError): item["payload"] = {}
            result.append(item)
        return result

    def get_case(self, case_id: str) -> dict[str, Any] | None:
        with self._db() as con:
            row = con.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
        if row is None: return None
        item = dict(row)
        item["payload"] = json.loads(item.pop("payload_json"))
        return item

    def list_events(self, case_id: str, limit: int = 500) -> list[dict[str, Any]]:
        with self._db() as con:
            rows = con.execute("SELECT * FROM events WHERE case_id=? ORDER BY id DESC LIMIT ?", (case_id, limit)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try: item["detail"] = json.loads(item.pop("detail_json"))
            except (ValueError, TypeError): item["detail"] = {}
            result.append(item)
        return result

    def get_setting(self, key: str, default: str = "") -> str:
        """Lit un paramètre applicatif persistant, indépendant des dossiers."""
        with self._db() as con:
            row = con.execute(
                "SELECT setting_value FROM app_settings WHERE setting_key=?", (str(key),)
            ).fetchone()
        return str(row["setting_value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        """Enregistre un paramètre applicatif et sa date de mise à jour."""
        with self._db() as con:
            con.execute(
                """INSERT INTO app_settings(setting_key,setting_value,updated_at) VALUES(?,?,?)
                   ON CONFLICT(setting_key) DO UPDATE SET
                   setting_value=excluded.setting_value, updated_at=excluded.updated_at""",
                (str(key), str(value), _maintenant()),
            )

    def upsert_contact(self, *, mine_code: str, mine_name: str, nom: str, fonction: str,
                       email: str, telephone: str = "", actif: bool = True) -> None:
        with self._db() as con:
            con.execute(
                """INSERT INTO mine_contacts(mine_code,mine_name,nom,fonction,email,telephone,actif,updated_at)
                   VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(mine_code,email,fonction) DO UPDATE SET
                   mine_name=excluded.mine_name,nom=excluded.nom,telephone=excluded.telephone,
                   actif=excluded.actif,updated_at=excluded.updated_at""",
                (mine_code, mine_name, nom.strip(), fonction.strip(), email.strip(), telephone.strip(),
                 int(actif), _maintenant()),
            )

    def list_contacts(self, mine_code: str | None = None, actifs_seulement: bool = True) -> list[dict[str, Any]]:
        sql = "SELECT * FROM mine_contacts WHERE 1=1"
        params: list[Any] = []
        if mine_code:
            sql += " AND mine_code=?"; params.append(mine_code)
        if actifs_seulement: sql += " AND actif=1"
        sql += " ORDER BY mine_name, fonction, nom"
        with self._db() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    def replace_stock_for_mine(self, mine_code: str, rows: Iterable[Mapping[str, Any]]) -> int:
        data = list(rows)
        now = _maintenant()
        with self._db() as con:
            con.execute("DELETE FROM stock_records WHERE mine_code=?", (mine_code,))
            for r in data:
                con.execute(
                    """INSERT INTO stock_records(mine_code,mine_name,code_article,code_oracle,code_sap,
                       designation,quantite,unite,date_stock,imported_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (mine_code, r["mine_name"], r["code_article"], r.get("code_oracle", ""),
                     r.get("code_sap", ""), r["designation"], float(r["quantite"]),
                     r.get("unite", "Pce"), r.get("date_stock", ""), now),
                )
        return len(data)

    def search_stock(self, query: str = "", mine_codes: Iterable[str] | None = None) -> list[dict[str, Any]]:
        q = f"%{query.strip()}%"
        sql = "SELECT * FROM stock_records WHERE (code_article LIKE ? OR code_oracle LIKE ? OR code_sap LIKE ? OR designation LIKE ?)"
        params: list[Any] = [q, q, q, q]
        codes = list(mine_codes or [])
        if codes:
            sql += " AND mine_code IN (" + ",".join("?" for _ in codes) + ")"
            params.extend(codes)
        sql += " ORDER BY mine_name, designation"
        with self._db() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    def save_mail(self, *, case_id: str, direction: str, destinataire: str, sujet: str,
                  corps: str, statut: str, provider_id: str = "") -> int:
        with self._db() as con:
            cur = con.execute(
                """INSERT INTO mail_messages(case_id,direction,destinataire,sujet,corps,statut,provider_id,created_at)
                   VALUES(?,?,?,?,?,?,?,?)""",
                (case_id, direction, destinataire, sujet, corps, statut, provider_id, _maintenant()),
            )
            return int(cur.lastrowid)

    def list_mail(self, case_id: str | None = None, limit: int = 500) -> list[dict[str, Any]]:
        sql = "SELECT * FROM mail_messages"; params: list[Any] = []
        if case_id: sql += " WHERE case_id=?"; params.append(case_id)
        sql += " ORDER BY message_id DESC LIMIT ?"; params.append(limit)
        with self._db() as con:
            return [dict(r) for r in con.execute(sql, params).fetchall()]

    def save_ai_analysis(self, *, case_id: str, fournisseur: str, modele: str,
                         prompt_version: str, resultat: Mapping[str, Any]) -> int:
        with self._db() as con:
            cur = con.execute(
                "INSERT INTO ai_analyses(case_id,fournisseur,modele,prompt_version,resultat_json,created_at) VALUES(?,?,?,?,?,?)",
                (case_id, fournisseur, modele, prompt_version, _json(dict(resultat)), _maintenant()),
            )
            return int(cur.lastrowid)

    def list_ai_analyses(self, case_id: str | None = None, limit: int = 100) -> list[dict[str, Any]]:
        sql = "SELECT * FROM ai_analyses"; params: list[Any] = []
        if case_id: sql += " WHERE case_id=?"; params.append(case_id)
        sql += " ORDER BY analysis_id DESC LIMIT ?"; params.append(limit)
        with self._db() as con:
            rows = con.execute(sql, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["resultat"] = json.loads(item.pop("resultat_json"))
            result.append(item)
        return result


_STORE: PDRCStore | None = None

def obtenir_store() -> PDRCStore:
    global _STORE
    if _STORE is None:
        _STORE = PDRCStore()
    return _STORE
