import argparse
import sys

# Evite les crashs d'encodage (UnicodeEncodeError) sur Windows en remplacant les caracteres invalides
if sys.stdout:
    sys.stdout.reconfigure(errors='replace')
if sys.stderr:
    sys.stderr.reconfigure(errors='replace')

import config

def parse_args():
    parser = argparse.ArgumentParser(
        description="Agent de Gestion des Notifications LinkedIn via LangGraph, Gmail et WhatsApp."
    )
    parser.add_argument(
        "--force-summary",
        action="store_true",
        help="Force l'envoi du résumé WhatsApp aujourd'hui même si l'intervalle de 3 jours n'est pas écoulé."
    )
    parser.add_argument(
        "--no-dry-run",
        action="store_true",
        help="Désactive le mode simulation (exécute de vraies modifications sur Gmail et envoie de vrais messages WhatsApp)."
    )
    return parser.parse_args()

def main():
    args = parse_args()
    
    # Gestion des surcharges de configuration via arguments
    if args.no_dry_run:
        config.DRY_RUN = False
        print("[CONFIG] Mode réel activé via ligne de commande (DRY_RUN = False).")
    else:
        print(f"[CONFIG] Mode simulation actif (DRY_RUN = {config.DRY_RUN}). Utilisez '--no-dry-run' pour exécuter en réel.")
        
    if args.force_summary:
        print("[CONFIG] Envoi forcé du résumé WhatsApp activé.")
        
    # Importation retardée de l'agent pour s'assurer que config est bien initialisé avant
    from agent import agent
    import db
    
    # Surcharge temporaire en BDD pour forcer l'envoi du résumé si demandé
    if args.force_summary:
        # Pour forcer le résumé, on modifie temporairement la condition de temps
        # en faisant croire que le dernier résumé a été envoyé il y a plus de 3 jours.
        # Nous allons injecter cette logique directement en forçant should_send_summary à True
        db.should_send_summary = lambda interval_days=3: True

    print("\nLancement de l'agent de gestion LinkedIn...")
    
    # État initial de l'agent
    initial_state = {
        "emails_to_process": [],
        "processed_emails": [],
        "summary_sent": False,
        "error": ""
    }
    
    # Exécution du graphe
    try:
        final_state = agent.invoke(initial_state)
        
        # Affichage du rapport d'exécution
        print("\n================ Rapport d'execution ================")
        if final_state.get("error"):
            print(f"[ERREUR] Termine avec erreur : {final_state['error']}")
        else:
            emails_count = len(final_state.get("emails_to_process", []))
            processed_count = len(final_state.get("processed_emails", []))
            print("[OK] Execution terminee avec succes.")
            print(f"Nouveaux e-mails recuperes : {emails_count}")
            print(f"E-mails classifies et ranges : {processed_count}")
            
            # Affichage rapide de la répartition
            if processed_count > 0:
                categories = [e["category"] for e in final_state["processed_emails"]]
                urgent = categories.count("urgent")
                normal = categories.count("normal")
                unnecessary = categories.count("unnecessary")
                print(f"   - Urgent : {urgent} | Normal : {normal} | Inutile : {unnecessary}")
                
            summary_status = "Envoye" if final_state.get("summary_sent") else "Non requis ou reporte"
            print(f"Statut du resume WhatsApp : {summary_status}")
        print("=====================================================\n")
        
    except Exception as e:
        print(f"\n[ERREUR] Une exception critique est survenue lors de l'execution de l'agent : {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
