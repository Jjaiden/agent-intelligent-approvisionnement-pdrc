from approvisionnement.persistance import PDRCStore


def test_persistance_dossier_et_evenements(tmp_path):
    store=PDRCStore(tmp_path/"pdrc.sqlite")
    store.save_case(case_id="C-1",mine_code="SID",mine_name="Sidi Chennane",criticite=1,
                    procedure_code="NORMALE",statut="EN_ATTENTE_DOCUMENTS",payload={"preparateur":"Test"})
    store.save_case(case_id="C-1",mine_code="SID",mine_name="Sidi Chennane",criticite=1,
                    procedure_code="NORMALE",statut="DOCUMENTS_COMPLETS",payload={"preparateur":"Test"})
    assert store.get_case("C-1")["statut"]=="DOCUMENTS_COMPLETS"
    assert len(store.list_events("C-1"))==2


def test_contacts_stock_et_mails(tmp_path):
    store=PDRCStore(tmp_path/"pdrc.sqlite")
    store.upsert_contact(mine_code="MEA",mine_name="Merah Lahrrach (MEA)",nom="Agent",fonction="Responsable stock",email="agent@example.test")
    assert store.list_contacts("MEA")[0]["email"]=="agent@example.test"
    rows=[{"mine_name":"Sidi Daoui","code_article":"A-1","designation":"Roue","quantite":4}]
    assert store.replace_stock_for_mine("SDD",rows)==1
    assert store.search_stock("A-1")[0]["quantite"]==4
    store.save_mail(case_id="C-1",direction="SORTANT",destinataire="x@example.test",sujet="Sujet",corps="Corps",statut="BROUILLON")
    assert store.list_mail()[0]["statut"]=="BROUILLON"
