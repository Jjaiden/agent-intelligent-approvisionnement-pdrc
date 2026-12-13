"""Évalue/resume le benchmark PDRC sur Groq sans envoyer les attendus au modèle.

Exemples :
  python scripts/evaluer_groq.py
  python scripts/evaluer_groq.py --rapport reports/benchmark_groq_....json --only-failed
  python scripts/evaluer_groq.py --pause 4 --retries 2
"""
from __future__ import annotations
import argparse, json, os, sys, time
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Any
ROOT=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(ROOT/"src"))
from approvisionnement.ia.analyse.fournisseur_groq import FournisseurGroq, LimiteUtilisationGroqErreur
from approvisionnement.ia.analyse.service import ServiceAnalyseIntelligente
from approvisionnement.ia.analyse.serialisation import resultat_depuis_payload
from approvisionnement.ia.evaluation import JEU_ESSAI, evaluer_jeu_essai


def resultat_dict(r: Any) -> dict[str,Any]:
    return {"version_schema":r.version_schema,"case_id":r.case_id,"statut":r.statut.value,"resume":r.resume,
        "constats":[{"categorie":c.categorie.value,"niveau_attention":c.niveau_attention.value,"titre":c.titre,
            "description":c.description,"recommandation":c.recommandation,"preuves":[
                {"type_source":p.type_source.value,"id_source":p.id_source,"extrait":p.extrait,"page":p.page,"numero_ligne":p.numero_ligne} for p in c.preuves]} for c in r.constats],
        "limites":list(r.limites),"revue_humaine_requise":r.revue_humaine_requise}


def charger_resultats_precedents(path: Path) -> tuple[dict[str,Any],list[dict[str,Any]]]:
    data=json.loads(path.read_text(encoding="utf-8")); by_id={c.case_id:c for c in JEU_ESSAI}; parsed={}; reports=[]
    for entry in data.get("scenarios",[]):
        cid=entry.get("case_id")
        if entry.get("reussite_technique") and cid in by_id and entry.get("resultat"):
            parsed[cid]=resultat_depuis_payload(entry["resultat"],by_id[cid].entree)
        if cid: reports.append(entry)
    return parsed,reports


def main() -> int:
    parser=argparse.ArgumentParser(description="Benchmark du fournisseur Groq PDRC")
    parser.add_argument("--rapport",type=Path,help="Rapport précédent utilisé pour une reprise")
    parser.add_argument("--only-failed",action="store_true",help="Ne rejoue que les scénarios en échec du rapport")
    parser.add_argument("--pause",type=float,default=float(os.getenv("GROQ_BENCHMARK_PAUSE_SECONDS","3.0")))
    parser.add_argument("--retries",type=int,default=int(os.getenv("GROQ_BENCHMARK_RETRIES","1")))
    args=parser.parse_args()
    if not os.getenv("GROQ_API_KEY","").strip(): print("ERREUR : GROQ_API_KEY n'est pas définie."); return 2
    if args.pause<0 or args.retries<0: print("ERREUR : pause et reprises doivent être positives."); return 2
    resultats={}; reports=[]
    if args.rapport:
        if not args.rapport.exists(): print("ERREUR : rapport de reprise introuvable."); return 2
        try: resultats,reports=charger_resultats_precedents(args.rapport)
        except Exception as exc: print(f"ERREUR : lecture du rapport : {exc}"); return 2
    report_by_id={x.get("case_id"):x for x in reports}
    if args.only_failed:
        if not args.rapport: print("ERREUR : --only-failed nécessite --rapport."); return 2
        targets=[c for c in JEU_ESSAI if c.case_id not in resultats]
    elif args.rapport:
        targets=[c for c in JEU_ESSAI if c.case_id not in resultats]
    else: targets=list(JEU_ESSAI)
    try: provider=FournisseurGroq(); service=ServiceAnalyseIntelligente(provider)
    except Exception as exc: print(f"ERREUR initialisation Groq : {exc}"); return 2
    print(f"ÉVALUATION GROQ — {len(targets)} scénario(s) à exécuter sur {len(JEU_ESSAI)}")
    print(f"Modèle : {provider.model} | Pause : {args.pause:.1f}s | Reprises 429 : {args.retries}")
    last_start=None; total_start=perf_counter()
    for idx,cas in enumerate(targets,1):
        if last_start is not None:
            wait=args.pause-(perf_counter()-last_start)
            if wait>0: time.sleep(wait)
        started=perf_counter(); last_start=started; attempts=0; error=None; result=None
        print(f"[{idx:02d}/{len(targets):02d}] {cas.case_id} — {cas.famille} ...",end=" ",flush=True)
        while attempts<=args.retries:
            attempts+=1
            try:
                result=service.analyser(cas.entree); error=None; break
            except LimiteUtilisationGroqErreur as exc:
                error=exc
                if attempts>args.retries: break
                retry=exc.retry_after_seconds or min(30*attempts,90)
                # Ne pas bloquer plusieurs minutes en cas de quota quotidien : on journalise et reprendra plus tard.
                if retry>90: break
                print(f"429, attente {retry:.0f}s, reprise {attempts}/{args.retries}...",end=" ",flush=True)
                time.sleep(retry+1)
            except Exception as exc:
                error=exc; break
        duration=round(perf_counter()-started,3)
        if result is not None:
            resultats[cas.case_id]=result
            reports=[x for x in reports if x.get("case_id")!=cas.case_id]
            reports.append({"case_id":cas.case_id,"famille":cas.famille,"objectif":cas.objectif,
                "reussite_technique":True,"tentatives":attempts,"duree_secondes":duration,"resultat":resultat_dict(result)})
            print(f"OK — {result.statut.value}, {len(result.constats)} constat(s), {duration:.1f}s")
        else:
            reports=[x for x in reports if x.get("case_id")!=cas.case_id]
            reports.append({"case_id":cas.case_id,"famille":cas.famille,"objectif":cas.objectif,
                "reussite_technique":False,"tentatives":attempts,"duree_secondes":duration,
                "erreur":f"{type(error).__name__}: {error}" if error else "Erreur inconnue"})
            print(f"ÉCHEC — {type(error).__name__}: {error}")
        # Écriture d'un rapport intermédiaire pour qu'une interruption n'efface pas le travail.
        outdir=ROOT/"reports"; outdir.mkdir(exist_ok=True)
        outpath=outdir/"benchmark_groq_reprise.json"
        bilan=evaluer_jeu_essai(resultats,JEU_ESSAI)
        outpath.write_text(json.dumps({"type_rapport":"EVALUATION_LLM_PDRC","version":"2.0",
            "date_execution":datetime.now().astimezone().isoformat(timespec="seconds"),"fournisseur":"GroqCloud",
            "modele":provider.model,"scenarios_total":len(JEU_ESSAI),"appels_reussis":len(resultats),
            "appels_echoues":len(JEU_ESSAI)-len(resultats),"metriques_evaluateur":bilan.vers_dictionnaire(),
            "scenarios":reports,"note":"Benchmark synthétique. Les attendus restent locaux et ne sont pas transmis au modèle."},ensure_ascii=False,indent=2),encoding="utf-8")
    duration=perf_counter()-total_start; bilan=evaluer_jeu_essai(resultats,JEU_ESSAI)
    print("\nBILAN ACTUEL (résultats réussis uniquement)")
    print(f"Scénarios réussis : {len(resultats)}/{len(JEU_ESSAI)} | Échecs : {len(JEU_ESSAI)-len(resultats)}")
    print(f"Précision : {bilan.precision:.1%} | Rappel : {bilan.rappel:.1%} | F1 : {bilan.f1:.1%}")
    print(f"Statuts : {bilan.taux_statut_correct:.1%} | Preuves vérifiables : {bilan.taux_preuves_verifiables:.1%} | Sans fausse alerte : {bilan.taux_sans_fausse_alerte:.1%}")
    print(f"Durée de cette session : {duration:.1f}s | Rapport : reports/benchmark_groq_reprise.json")
    return 0 if len(resultats)==len(JEU_ESSAI) else 1

if __name__=="__main__": raise SystemExit(main())
