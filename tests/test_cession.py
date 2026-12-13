import pytest

from approvisionnement.cession import (
    ORDRE_INFORMATIONS_CESSION,
    DemandeCession,
    EtatCession,
    ReponseCession,
    creer_demande_cession,
    enregistrer_reponse,
    generer_courriel_cession,
    generer_tableau_recapitulatif,
    marquer_courriel_envoye,
)


def demande_valide(**modifications):
    donnees = {
        "description": "Vérin de suspension",
        "code_oracle": "OR-123",
        "code_sap": "SAP-456",
        "quantite_demandee": 4,
        "quantite_en_stock": 6,
        "mine_source": "Beni Amir",
    }
    donnees.update(modifications)
    return creer_demande_cession(**donnees)


def test_ordre_des_cinq_informations_est_conforme_au_processus():
    assert ORDRE_INFORMATIONS_CESSION == (
        "description",
        "code_oracle",
        "code_sap",
        "quantite_demandee",
        "quantite_en_stock",
    )


def test_creation_d_une_demande_de_cession_valide():
    demande = demande_valide()
    assert demande.etat is EtatCession.PREPAREE
    assert demande.description == "Vérin de suspension"
    assert demande.mine_source == "Beni Amir"


def test_refuse_une_mine_source_egale_a_sidi_chennane():
    with pytest.raises(ValueError, match="trois autres mines"):
        demande_valide(mine_source="Sidi Chennane")


@pytest.mark.parametrize(
    "champ",
    ["description", "code_oracle", "code_sap", "mine_source"],
)
def test_refuse_un_champ_textuel_vide(champ):
    with pytest.raises(ValueError):
        demande_valide(**{champ: "  "})


def test_quantite_demandee_doit_etre_positive():
    with pytest.raises(ValueError, match="strictement positive"):
        demande_valide(quantite_demandee=0)


def test_quantite_en_stock_peut_etre_nulle():
    demande = demande_valide(quantite_en_stock=0)
    assert demande.quantite_en_stock == 0


@pytest.mark.parametrize("valeur", [True, 2.5, "4"])
def test_quantites_doit_etre_un_entier_et_non_un_booleen_ou_texte(valeur):
    with pytest.raises(TypeError):
        demande_valide(quantite_demandee=valeur)


def test_quantite_stock_inferieure_est_conservee_sans_rejet_automatique():
    demande = demande_valide(quantite_demandee=8, quantite_en_stock=3)
    courriel = generer_courriel_cession(demande)
    assert demande.quantite_en_stock == 3
    assert "inférieure à la quantité demandée" in courriel.corps


def test_tableau_recapitulatif_contient_les_cinq_informations_et_la_mine_source():
    tableau = generer_tableau_recapitulatif(demande_valide())
    assert list(tableau[0]) == [
        "Description",
        "Code Oracle",
        "Code SAP",
        "Quantité demandée",
        "Quantité en stock",
        "Mine source",
    ]


def test_generation_du_courriel_sans_envoi_reel():
    courriel = generer_courriel_cession(
        demande_valide(), destinataire="responsable@exemple.ma"
    )
    assert courriel.destinataire == "responsable@exemple.ma"
    assert "Demande de cession" in courriel.objet
    assert "Code Oracle : OR-123" in courriel.corps
    assert "Beni Amir" in courriel.corps


def test_demande_ne_peut_pas_etre_validee_avant_l_envoi_et_la_reponse():
    with pytest.raises(ValueError, match="en attente de réponse"):
        enregistrer_reponse(
            demande_valide(),
            ReponseCession(True, "Responsable mine source", "Responsable magasin"),
        )


def test_apres_envoi_la_demande_est_en_attente_de_reponse():
    demande = marquer_courriel_envoye(demande_valide())
    assert demande.etat is EtatCession.EN_ATTENTE_REPONSE


def test_reponse_positive_valide_la_cession():
    demande = marquer_courriel_envoye(demande_valide())
    resultat = enregistrer_reponse(
        demande,
        ReponseCession(
            confirmation_positive=True,
            repondant="M. X",
            fonction="Responsable de la mine source",
            commentaire="Stock disponible et transfert accepté.",
        ),
    )
    assert resultat.etat is EtatCession.VALIDEE
    assert resultat.reponse is not None
    assert resultat.reponse.confirmation_positive is True


def test_reponse_negative_ne_valide_pas_la_cession():
    demande = marquer_courriel_envoye(demande_valide())
    resultat = enregistrer_reponse(
        demande,
        ReponseCession(
            confirmation_positive=False,
            repondant="M. Y",
            fonction="Responsable de la mine source",
            commentaire="Stock indisponible.",
        ),
    )
    assert resultat.etat is EtatCession.REFUSEE


def test_une_demande_deja_envoyee_ne_peut_pas_etre_marquee_envoyee_une_seconde_fois():
    demande = marquer_courriel_envoye(demande_valide())
    with pytest.raises(ValueError, match="Seule une demande préparée"):
        marquer_courriel_envoye(demande)


def test_fonctionne_avec_une_demande_cession_immuable():
    demande = demande_valide()
    nouvelle_demande = marquer_courriel_envoye(demande)
    assert isinstance(nouvelle_demande, DemandeCession)
    assert demande.etat is EtatCession.PREPAREE
    assert nouvelle_demande.etat is EtatCession.EN_ATTENTE_REPONSE
