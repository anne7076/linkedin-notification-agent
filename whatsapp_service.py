from twilio.rest import Client
import config

def send_whatsapp_message(content: str) -> bool:
    """Envoie un message WhatsApp au destinataire configuré via Twilio."""
    if config.DRY_RUN:
        print("\n--- [SIMULATION WHATSAPP - DRY RUN] ---")
        print(f"De: {config.TWILIO_WHATSAPP_FROM}")
        print(f"À: {config.RECIPIENT_WHATSAPP_NUMBER}")
        print(f"Message :\n{content}")
        print("----------------------------------------\n")
        return True
        
    # Vérification des credentials requis en production
    if not config.TWILIO_ACCOUNT_SID or not config.TWILIO_AUTH_TOKEN or not config.RECIPIENT_WHATSAPP_NUMBER:
        print(
            "[ERREUR] Impossible d'envoyer le WhatsApp car des variables Twilio sont manquantes dans le fichier .env.\n"
            "Vérifiez que TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN et RECIPIENT_WHATSAPP_NUMBER sont bien configurés.\n"
            "Voici le message qui aurait dû être envoyé :\n"
            f"{content}"
        )
        return False
        
    try:
        client = Client(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
        
        # Envoi du message
        message = client.messages.create(
            from_=config.TWILIO_WHATSAPP_FROM,
            to=config.RECIPIENT_WHATSAPP_NUMBER,
            body=content
        )
        print(f"[SUCCESS] Message WhatsApp envoyé avec succès. SID : {message.sid}")
        return True
    except Exception as e:
        print(f"[ERREUR] Échec de l'envoi du message WhatsApp : {e}")
        return False
