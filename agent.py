import os
import re
from typing import TypedDict, List, Dict, Any
from pydantic import BaseModel, Field
from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.graph import StateGraph, START, END

import config
import db
import gmail_service
import whatsapp_service

# Configuration de la clé API pour LangChain
if config.GEMINI_API_KEY:
    os.environ["GEMINI_API_KEY"] = config.GEMINI_API_KEY



class SingleEmailClassification(BaseModel):
    gmail_id: str = Field(..., description="L'identifiant unique de l'e-mail (gmail_id).")
    category: str = Field(
        ..., 
        description="Catégorie de l'e-mail: 'urgent' (messages personnels, relances importantes, offres d'emploi directes), 'normal' (demandes de connexion simples, vues de profil, alertes d'offres d'emploi génériques), ou 'unnecessary' (actualités, newsletters, posts populaires, suggestions d'amis)."
    )
    summary: str = Field(
        ..., 
        description="Résumé en une ou deux phrases en français de l'e-mail (qui écrit, pourquoi, et le sujet principal)."
    )
    action_required: str = Field(
        ..., 
        description="Action précise requise de la part de l'utilisateur (ex: 'Répondre au message', 'Accepter l'invitation', 'Consulter l'offre', 'Aucune')."
    )
    link: str = Field(
        ..., 
        description="Lien direct extrait de l'e-mail pour entreprendre l'action (par exemple, le bouton principal ou un lien commençant par https://www.linkedin.com/comm/)."
    )

class BatchEmailClassification(BaseModel):
    classifications: List[SingleEmailClassification] = Field(
        ..., 
        description="La liste des classifications pour chacun des e-mails soumis dans le lot."
    )

# Définition de l'état du graphe (State)
class AgentState(TypedDict):
    emails_to_process: List[Dict[str, Any]]
    processed_emails: List[Dict[str, Any]]
    summary_sent: bool
    error: str

# 1. NODE : Récupération des e-mails
def fetch_emails_node(state: AgentState) -> Dict[str, Any]:
    print("\n--- [NODE] Récupération des e-mails LinkedIn ---")
    try:
        service = gmail_service.get_gmail_service()
        raw_emails = gmail_service.fetch_linkedin_emails(service, max_results=30)
        
        # Identifie les e-mails non traités
        msg_ids_to_fetch = [msg["id"] for msg in raw_emails if not db.email_exists(msg["id"])]
        
        # Récupère tous les détails en un seul batch
        emails_to_process = gmail_service.fetch_email_details_batch(service, msg_ids_to_fetch)
                
        print(f"Trouvé {len(emails_to_process)} nouveaux e-mails LinkedIn à classifier.")
        return {"emails_to_process": emails_to_process, "processed_emails": [], "summary_sent": False, "error": ""}
    except Exception as e:
        print(f"Erreur dans fetch_emails_node : {e}")
        return {"emails_to_process": [], "processed_emails": [], "summary_sent": False, "error": str(e)}

# Fonction utilitaire pour extraire sommairement un lien si le LLM échoue ou en mode mock
def extract_linkedin_link(text: str) -> str:
    # Recherche un lien LinkedIn de communication typique dans le mail
    match = re.search(r'https://www\.linkedin\.com/comm/[^\s"\'>]+', text)
    if match:
        return match.group(0)
    # Recherche un lien LinkedIn générique
    match = re.search(r'https://[^\s"\'>]*linkedin\.com[^\s"\'>]*', text)
    return match.group(0) if match else ""

# 2. NODE : Classification par le LLM
def classify_emails_node(state: AgentState) -> Dict[str, Any]:
    print("\n--- [NODE] Classification des e-mails ---")
    if state.get("error"):
        print("Saut du nœud car une erreur est déjà survenue.")
        return {}
        
    emails = state.get("emails_to_process", [])
    processed_emails = []
    
    if not emails:
        print("Aucun e-mail à classifier.")
        return {"processed_emails": []}
        
    try:
        # Vérification de la clé API Gemini
        use_llm = bool(config.GEMINI_API_KEY)
        if not use_llm:
            raise ValueError("Clé API Gemini manquante dans le fichier .env")
            
        llm = ChatGoogleGenerativeAI(model="gemini-3.1-flash-lite", temperature=0).with_structured_output(BatchEmailClassification)
        print("Utilisation de Gemini 2.5 Flash-Lite (en lot) pour la classification...")

        # Regroupe les e-mails par lots de 10
        batch_size = 10
        email_batches = [emails[i:i + batch_size] for i in range(0, len(emails), batch_size)]
        
        for batch_idx, batch in enumerate(email_batches, 1):
            print(f"Analyse du lot {batch_idx}/{len(email_batches)} ({len(batch)} e-mails)...")
            
            # Construit la description textuelle du lot
            emails_text = ""
            for idx, email in enumerate(batch, 1):
                emails_text += f"--- E-mail #{idx} ---\n"
                emails_text += f"Gmail ID: {email['gmail_id']}\n"
                emails_text += f"Sujet: {email['subject']}\n"
                emails_text += f"Expéditeur: {email['sender']}\n"
                emails_text += f"Date: {email['received_date']}\n"
                emails_text += f"Contenu:\n{email['body'][:2000]}\n\n"
            
            prompt = ChatPromptTemplate.from_messages([
                ("system", 
                 "Tu es un assistant de gestion d'e-mails d'élite. Ton rôle est de classifier un lot de notifications LinkedIn "
                 "pour aider l'utilisateur à ne pas manquer les messages importants. Analyse le sujet, l'expéditeur et le contenu de chaque e-mail fourni.\n"
                 "Catégorise chaque e-mail dans l'une de ces 3 classes :\n"
                 "- 'urgent' : messages directs, inmails, recruteurs qui vous écrivent personnellement, notifications de relance de discussions importantes.\n"
                 "- 'normal' : demandes d'ajout au réseau (invitations), notifications disant que quelqu'un a vu votre profil, alertes d'offres d'emploi recommandées.\n"
                 "- 'unnecessary' : actualités, posts populaires de votre réseau, activité de votre réseau, résumés hebdomadaires automatiques, suggestions d'amis ou de pages.\n"
                 "Pour CHAQUE e-mail de la liste, tu dois retourner une classification contenant l'ID Gmail exact correspondant (gmail_id), "
                 "la catégorie ('urgent', 'normal', 'unnecessary'), un court résumé en français, l'action requise et le lien direct associé (link)."),
                ("user", "Lot d'e-mails à analyser :\n\n{emails_text}")
            ])
            
            max_attempts = 4
            initial_delay = 5  # secondes
            batch_classifications = None
            
            import time
            for attempt in range(1, max_attempts + 1):
                try:
                    chain = prompt | llm
                    batch_classifications = chain.invoke({"emails_text": emails_text})
                    break
                except Exception as e:
                    error_str = str(e).lower()
                    is_rate_limit = "429" in error_str or "resource_exhausted" in error_str or "quota" in error_str
                    
                    if attempt == max_attempts:
                        raise e
                        
                    delay = initial_delay * (2 ** (attempt - 1))
                    if is_rate_limit:
                        print(f"Limite de requêtes atteinte (429/RESOURCE_EXHAUSTED). Attente de {delay}s avant la tentative {attempt + 1}/{max_attempts}...")
                    else:
                        print(f"Erreur d'appel Gemini ({e}). Attente de {delay}s avant la tentative {attempt + 1}/{max_attempts}...")
                    time.sleep(delay)
            
            classifications_by_id = {c.gmail_id: c for c in batch_classifications.classifications}
            
            for email in batch:
                gmail_id = email["gmail_id"]
                if gmail_id in classifications_by_id:
                    c = classifications_by_id[gmail_id]
                    processed_email = {
                        "gmail_id": gmail_id,
                        "subject": email["subject"],
                        "sender": email["sender"],
                        "received_date": email["received_date"],
                        "category": c.category,
                        "summary": c.summary,
                        "action_required": c.action_required,
                        "link": c.link or extract_linkedin_link(email["body"])
                    }
                    print(f" -> E-mail '{email['subject']}' classé : [{c.category.upper()}] | Action: {c.action_required}")
                    processed_emails.append(processed_email)
                else:
                    raise ValueError(f"Erreur de classification : l'ID Gmail {gmail_id} est manquant dans la réponse structurée du LLM.")
                    
        return {"processed_emails": processed_emails}
    except Exception as e:
        print(f"Erreur lors de la classification LLM : {e}")
        return {"error": str(e)}

# 3. NODE : Actions sur Gmail (sauvegarde BDD et rangement)
def process_actions_node(state: AgentState) -> Dict[str, Any]:
    print("\n--- [NODE] Enregistrement en base de données et Rangement Gmail ---")
    if state.get("error"):
        print("Saut du nœud car une erreur est déjà survenue.")
        return {}
        
    processed_emails = state.get("processed_emails", [])
    
    if not processed_emails:
        print("Aucun e-mail traité à sauvegarder ou à archiver.")
        return {}
        
    try:
        service = gmail_service.get_gmail_service()
    except Exception as e:
        print(f"Impossible de se connecter à Gmail pour ranger les e-mails : {e}")
        service = None
        
    # 1. Sauvegarde individuelle en BDD
    for email in processed_emails:
        db.save_email(email)
        
    # 2. Déplacement par lot dans Gmail
    if service:
        # Regroupe les IDs par catégorie
        email_ids_by_category = {}
        for email in processed_emails:
            cat = email["category"]
            if cat not in email_ids_by_category:
                email_ids_by_category[cat] = []
            email_ids_by_category[cat].append(email["gmail_id"])
            
        # Appelle la méthode d'archivage et changement de libellés en lot
        gmail_service.batch_move_emails_to_labels(service, email_ids_by_category)
    else:
        print("Déplacement Gmail sauté car le service Gmail n'est pas disponible.")
            
    print(f"{len(processed_emails)} e-mails traités.")
    return {}

# 4. NODE : Génération et envoi du résumé WhatsApp
def check_and_send_summary_node(state: AgentState) -> Dict[str, Any]:
    print("\n--- [NODE] Vérification du résumé WhatsApp ---")
    if state.get("error"):
        print("Saut du nœud car une erreur est déjà survenue.")
        return {"summary_sent": False}
        
    # 1. Vérifie s'il est temps d'envoyer le résumé (tous les 3 jours)
    # Note: On peut outrepasser cette vérification s'il y a un paramètre de force
    time_to_send = db.should_send_summary(interval_days=3)
    
    if not time_to_send:
        print("L'intervalle de 3 jours n'est pas encore écoulé. Aucun résumé WhatsApp à envoyer aujourd'hui.")
        return {"summary_sent": False}
        
    # 2. Récupère les e-mails urgents non envoyés
    urgent_emails = db.get_unsent_urgent_emails()
    
    if config.DRY_RUN:
        # En mode simulation, on inclut aussi les e-mails urgents traités dans cette session
        session_urgents = [e for e in state.get("processed_emails", []) if e.get("category") == "urgent"]
        existing_ids = {e["gmail_id"] for e in urgent_emails}
        for email in session_urgents:
            if email["gmail_id"] not in existing_ids:
                urgent_emails.append(email)
    
    if not urgent_emails:
        print("Aucun nouvel e-mail urgent/important en attente de résumé.")
        return {"summary_sent": False}
        
    print(f"Compilation de {len(urgent_emails)} e-mails urgents pour WhatsApp...")
    
    # 3. Construit le message de résumé
    message_lines = [
        "🔔 *RÉSUMÉ LINKEDIN URGENT* 🔔",
        "Voici les notifications importantes des 3 derniers jours qui requièrent votre attention :\n"
    ]
    
    gmail_ids_to_mark = []
    
    for idx, email in enumerate(urgent_emails, 1):
        gmail_ids_to_mark.append(email["gmail_id"])
        
        subject = email.get("subject", "Sans objet")
        summary = email.get("summary", "Pas de résumé disponible")
        action = email.get("action_required", "Aucune")
        link = email.get("link", "")
        
        message_lines.append(f"{idx}. *Sujet* : {subject}")
        message_lines.append(f"   *Résumé* : {summary}")
        message_lines.append(f"   *Action requise* : {action}")
        if link:
            message_lines.append(f"   *Lien* : {link}")
        message_lines.append("") # Ligne vide de séparation
        
    summary_content = "\n".join(message_lines)
    
    # 4. Envoi le message
    success = whatsapp_service.send_whatsapp_message(summary_content)
    
    if success:
        # Enregistre le succès et marque les e-mails comme traités
        db.mark_emails_as_sent(gmail_ids_to_mark)
        db.save_sent_summary(summary_content, len(urgent_emails))
        print("Résumé WhatsApp envoyé et e-mails marqués comme résumés.")
        return {"summary_sent": True}
    else:
        print("Échec de l'envoi du résumé WhatsApp. Les e-mails restent en attente.")
        return {"summary_sent": False}

# Construction du graphe d'état
def create_agent_graph():
    workflow = StateGraph(AgentState)
    
    # Ajout des nœuds
    workflow.add_node("fetch_emails", fetch_emails_node)
    workflow.add_node("classify_emails", classify_emails_node)
    workflow.add_node("process_actions", process_actions_node)
    workflow.add_node("check_and_send_summary", check_and_send_summary_node)
    
    # Définition des liaisons (Edges)
    workflow.add_edge(START, "fetch_emails")
    workflow.add_edge("fetch_emails", "classify_emails")
    workflow.add_edge("classify_emails", "process_actions")
    workflow.add_edge("process_actions", "check_and_send_summary")
    workflow.add_edge("check_and_send_summary", END)
    
    # Compilation
    return workflow.compile()

# Instance globale de l'agent
agent = create_agent_graph()
