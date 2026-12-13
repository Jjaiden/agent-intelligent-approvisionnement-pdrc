"""Diagnostic administrateur des connexions de messagerie, sans envoi de message."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from approvisionnement.configuration import charger_configuration
from approvisionnement.integrations.messagerie import (
    ConfigurationIMAP,
    ConfigurationSMTP,
    tester_connexion_imap,
    tester_connexion_smtp,
)


def main() -> int:
    charger_configuration()
    erreurs = 0
    print("DIAGNOSTIC ADMINISTRATEUR — MESSAGERIE PDRC")
    print("Aucun courriel n'est envoyé et aucun message n'est lu ou modifié.\n")

    smtp = ConfigurationSMTP.depuis_env()
    if smtp is None:
        erreurs += 1
        print("SMTP : NON CONFIGURÉ — vérifier les paramètres SMTP dans .env")
    else:
        try:
            print("SMTP :", tester_connexion_smtp(smtp))
        except Exception as exc:
            erreurs += 1
            print(f"SMTP : ÉCHEC — {type(exc).__name__}: {exc}")

    imap = ConfigurationIMAP.depuis_env()
    if imap is None:
        erreurs += 1
        print("IMAP : NON CONFIGURÉ — vérifier les paramètres IMAP dans .env")
    else:
        try:
            print("IMAP :", tester_connexion_imap(imap))
        except Exception as exc:
            erreurs += 1
            print(f"IMAP : ÉCHEC — {type(exc).__name__}: {exc}")

    if erreurs:
        print("\nDiagnostic terminé avec un ou plusieurs éléments à corriger.")
        return 1
    print("\nLes deux connexions sont authentifiées. Cela ne garantit pas la livraison d'un courriel au destinataire.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
