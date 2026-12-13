from approvisionnement.mines import MINES, obtenir_mine, mines_sources, valider_mine_source


def test_referentiel_comprend_les_quatre_mines_du_prototype():
    assert {m.code for m in MINES} == {"SID", "SDD", "MEA", "BA"}


def test_alias_merah_est_reconnu():
    assert obtenir_mine("Merah El Ahrarach").code == "MEA"


def test_sources_excluent_la_mine_destinataire():
    assert {m.code for m in mines_sources("SID")} == {"SDD", "MEA", "BA"}


def test_mine_destination_ne_peut_pas_etre_source():
    try:
        valider_mine_source("Sidi Chennane")
    except ValueError:
        pass
    else:
        raise AssertionError("La mine principale ne doit pas être sa propre source.")


def test_adresses_de_test_partenaire_sont_configurees_sans_inventer_de_contacts():
    adresses = {m.code: m.email_contact for m in MINES}
    assert adresses["SID"] == ""
    assert adresses["SDD"] == "fatimaezzahraeigourzal91@gmail.com"
    assert adresses["MEA"] == "afaf.krouit04@gmail.com"
    assert adresses["BA"] == "ezzahraefatimaezzahrae@gmail.com"
