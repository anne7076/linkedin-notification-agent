import os
from pathlib import Path
from dotenv import load_dotenv

# Chemin vers le dossier racine du projet
BASE_DIR = Path(__file__).resolve().parent

# Chargement du fichier .env
load_dotenv(BASE_DIR / ".env")

# Clés API & Tokens
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Configuration Twilio (WhatsApp)
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "whatsapp:+14155238886")  # Numéro de test Twilio par défaut
RECIPIENT_WHATSAPP_NUMBER = os.getenv("RECIPIENT_WHATSAPP_NUMBER")  # Votre numéro au format whatsapp:+212xxxxxxxx

# Paramètres généraux
DRY_RUN = os.getenv("DRY_RUN", "True").lower() in ("true", "1", "yes")

# Dossier de données persistantes
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Configuration Gmail
GMAIL_CREDENTIALS_FILE = DATA_DIR / "credentials.json"
GMAIL_TOKEN_FILE = DATA_DIR / "token.json"
GMAIL_LABELS = {
    "urgent": os.getenv("GMAIL_LABEL_URGENT", "LinkedIn/Urgent"),
    "normal": os.getenv("GMAIL_LABEL_NORMAL", "LinkedIn/Normal"),
    "unnecessary": os.getenv("GMAIL_LABEL_UNNECESSARY", "LinkedIn/Inutile"),
}
