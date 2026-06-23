import os
import base64
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import config

# Scope requis pour lire, labelliser et archiver les e-mails
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

def get_gmail_service():
    """Authentifie l'utilisateur et retourne l'objet service Gmail API."""
    creds = None
    
    # Le fichier token.json stocke les jetons d'accès et de rafraîchissement
    if os.path.exists(config.GMAIL_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(config.GMAIL_TOKEN_FILE, SCOPES)
        
    # S'il n'y a pas de jetons valides, on lance le flux de connexion
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(config.GMAIL_CREDENTIALS_FILE):
                raise FileNotFoundError(
                    f"\n[ERREUR] Le fichier '{config.GMAIL_CREDENTIALS_FILE.name}' est introuvable.\n"
                    "Veuillez le placer à la racine du projet ou dans le dossier 'data/'.\n"
                    "Pour le créer :\n"
                    "1. Allez sur Google Cloud Console (https://console.cloud.google.com/)\n"
                    "2. Créez un projet et activez la 'Gmail API'.\n"
                    "3. Configurez l'écran de consentement OAuth (Type externe, ajoutez votre email comme utilisateur de test).\n"
                    "4. Allez dans 'Identifiants' (Credentials) -> Créer des identifiants -> ID client OAuth (Application de bureau).\n"
                    "5. Téléchargez le fichier JSON, renommez-le en 'credentials.json' et placez-le à la racine ou dans 'data/'.\n"
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                config.GMAIL_CREDENTIALS_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)
            
        # Sauvegarde les jetons pour la prochaine exécution
        with open(config.GMAIL_TOKEN_FILE, "w") as token:
            token.write(creds.to_json())

    return build("gmail", "v1", credentials=creds)

def fetch_linkedin_emails(service, max_results=20):
    """Récupère les derniers e-mails provenant de LinkedIn dans la boîte de réception."""
    try:
        # Recherche les e-mails de linkedin.com dans l'INBOX
        query = "from:linkedin.com label:INBOX"
        results = service.users().messages().list(
            userId="me", q=query, maxResults=max_results
        ).execute()
        
        return results.get("messages", [])
    except HttpError as error:
        print(f"Une erreur est survenue lors de la récupération des e-mails : {error}")
        return []

def get_email_body(payload):
    """Extrait le corps de l'e-mail au format texte brut à partir du payload MIME."""
    body = ""
    if "parts" in payload:
        for part in payload["parts"]:
            mime_type = part.get("mimeType", "")
            if mime_type == "text/plain":
                data = part.get("body", {}).get("data", "")
                if data:
                    body += base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            elif mime_type == "text/html":
                # Fallback sur le HTML si le plain text n'est pas trouvé
                data = part.get("body", {}).get("data", "")
                if data and not body:
                    body += base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            elif "parts" in part:
                body += get_email_body(part)
    else:
        # Pas de structure multiparts, corps direct
        data = payload.get("body", {}).get("data", "")
        if data:
            body = base64.urlsafe_b64decode(data).decode("utf-8", errors="ignore")
            
    return body

def fetch_email_details_batch(service, msg_ids):
    """Récupère en lot le sujet, l'expéditeur, la date et le corps textuel pour une liste de messages."""
    if not msg_ids:
        return []
        
    results = {}
    
    def callback(request_id, response, exception):
        if exception is not None:
            print(f"Erreur lors de la lecture en lot du message {request_id} : {exception}")
        else:
            msg_id = response.get("id")
            payload = response.get("payload", {})
            headers = payload.get("headers", [])
            
            subject = "Sans objet"
            sender = "Inconnu"
            date = ""
            
            for header in headers:
                name = header.get("name", "").lower()
                if name == "subject":
                    subject = header.get("value", "")
                elif name == "from":
                    sender = header.get("value", "")
                elif name == "date":
                    date = header.get("value", "")
                    
            body = get_email_body(payload)
            results[msg_id] = {
                "gmail_id": msg_id,
                "subject": subject,
                "sender": sender,
                "received_date": date,
                "body": body
            }

    # Divise en lots de 10 messages max pour éviter la limite de requêtes concurrentes Gmail
    chunk_size = 10
    msg_id_chunks = [msg_ids[i:i + chunk_size] for i in range(0, len(msg_ids), chunk_size)]
    
    import time
    for idx, chunk in enumerate(msg_id_chunks):
        if idx > 0:
            time.sleep(0.5)  # Petit temps d'attente pour l'API
            
        try:
            batch = service.new_batch_http_request()
            for msg_id in chunk:
                batch.add(
                    service.users().messages().get(userId="me", id=msg_id, format="full"),
                    callback=callback,
                    request_id=msg_id
                )
            batch.execute()
        except Exception as e:
            print(f"Erreur lors de l'exécution du batch HTTP de lecture Gmail (lot {idx+1}) : {e}")
    
    # Conserve l'ordre initial des messages
    return [results[msg_id] for msg_id in msg_ids if msg_id in results]

def get_or_create_label(service, label_name):
    """Retourne l'ID d'un libellé existant ou le crée s'il n'existe pas."""
    try:
        results = service.users().labels().list(userId="me").execute()
        labels = results.get("labels", [])
        
        # Vérifie si le libellé existe déjà
        for label in labels:
            if label["name"].lower() == label_name.lower():
                return label["id"]
                
        # Le libellé n'existe pas, on le crée
        # Gestion des sous-dossiers (ex: "LinkedIn/Urgent")
        label_body = {
            "name": label_name,
            "labelListVisibility": "labelShow",
            "messageListVisibility": "show"
        }
        created_label = service.users().labels().create(
            userId="me", body=label_body
        ).execute()
        return created_label["id"]
        
    except HttpError as error:
        print(f"Erreur avec le libellé '{label_name}' : {error}")
        return None

def batch_move_emails_to_labels(service, email_ids_by_category):
    """Déplace en lot les e-mails vers les libellés appropriés en fonction de leur catégorie et les archive."""
    for category_name, msg_ids in email_ids_by_category.items():
        if not msg_ids:
            continue
            
        label_path = config.GMAIL_LABELS.get(category_name)
        if not label_path:
            print(f"Catégorie inconnue : {category_name}")
            continue
            
        if config.DRY_RUN:
            print(f"[SIMULATION] Déplacement en lot de {len(msg_ids)} e-mails vers '{label_path}' et archivage.")
            continue
            
        try:
            # Obtient ou crée l'ID du libellé personnalisé
            label_id = get_or_create_label(service, label_path)
            if not label_id:
                continue
                
            # Modifie les libellés en lot : ajoute le nouveau et supprime 'INBOX'
            service.users().messages().batchModify(
                userId="me",
                body={
                    "ids": msg_ids,
                    "addLabelIds": [label_id],
                    "removeLabelIds": ["INBOX"]
                }
            ).execute()
            print(f"[SUCCESS] {len(msg_ids)} e-mails déplacés vers '{label_path}' et archivés.")
        except Exception as error:
            print(f"Erreur lors du déplacement en lot pour la catégorie {category_name} : {error}")
