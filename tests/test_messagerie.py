import pytest
from approvisionnement.integrations.messagerie import (
    construire_email, extraire_case_id, suggerer_classification_cession,
)


def test_email_contient_token_case_id():
    msg=construire_email(destinataire="stock@example.test",expediteur="bdm@example.test",
        sujet="Demande",corps="Bonjour",case_id="PDRC-001")
    assert "[CASE_ID:PDRC-001]" in msg["Subject"]
    assert extraire_case_id(str(msg["Subject"]))=="PDRC-001"


def test_classification_positive_exige_disponibilite_et_accord():
    classe,_=suggerer_classification_cession("Le stock est disponible et nous donnons notre accord de transfert.")
    assert classe=="POSITIVE_SUGGEREE"
    classe,_=suggerer_classification_cession("Le stock est disponible.")
    assert classe=="A_CLARIFIER"


def test_classification_negative():
    classe,_=suggerer_classification_cession("Le stock est indisponible, nous refusons le transfert.")
    assert classe=="NEGATIVE_SUGGEREE"


def test_email_rejette_adresse_invalide():
    with pytest.raises(ValueError): construire_email(destinataire="bad",expediteur="b@example.test",sujet="a",corps="b",case_id="C")


def test_email_peut_inclure_piece_jointe():
    msg = construire_email(
        destinataire="stock@example.test", expediteur="bdm@example.test",
        sujet="Demande", corps="Veuillez trouver le DPRF.", case_id="PDRC-ATT-01",
        pieces_jointes=[("dprf.txt", b"contenu test", "text/plain")],
    )
    attachments = list(msg.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "dprf.txt"
    assert attachments[0].get_payload(decode=True) == b"contenu test"


def test_email_rejette_piece_jointe_vide():
    with pytest.raises(ValueError, match="vide"):
        construire_email(
            destinataire="stock@example.test", expediteur="bdm@example.test",
            sujet="Demande", corps="Texte", case_id="PDRC-ATT-02",
            pieces_jointes=[("vide.pdf", b"", "application/pdf")],
        )


def test_construire_email_ne_duplique_pas_case_id_si_sujet_et_corps_deja_marques():
    case_id = "PDRC-DOUBLON-01"
    sujet = f"[CASE_ID:{case_id}] Demande de validation"
    corps = (
        "Bonjour,\nVotre avis est demandé.\n\n"
        f"Référence de suivi : [CASE_ID:{case_id}]\n"
        f"Référence de suivi : [CASE_ID:{case_id}]"
    )
    msg = construire_email(
        destinataire="bdm@example.test", expediteur="prep@example.test",
        sujet=sujet, corps=corps, case_id=case_id,
    )
    assert str(msg["Subject"]).count(f"[CASE_ID:{case_id}]") == 1
    assert msg.get_content().count(f"[CASE_ID:{case_id}]") == 1
