import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional
import config

DB_PATH = config.DATA_DIR / "agent_storage.db"

def get_connection():
    return sqlite3.connect(DB_PATH)

def init_db():
    """Initialise les tables de la base de données s'il s'agit du premier lancement."""
    with get_connection() as conn:
        cursor = conn.cursor()
        
        # Table des e-mails traités
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS processed_emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gmail_id TEXT UNIQUE,
                subject TEXT,
                sender TEXT,
                received_date TEXT,
                category TEXT,
                summary TEXT,
                action_required TEXT,
                link TEXT,
                summarized_and_sent INTEGER DEFAULT 0, -- 0 = non envoyé, 1 = envoyé dans un résumé
                processed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Table de suivi des résumés envoyés
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sent_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                email_count INTEGER,
                content TEXT
            )
        """)
        conn.commit()

def email_exists(gmail_id: str) -> bool:
    """Vérifie si un e-mail a déjà été traité."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM processed_emails WHERE gmail_id = ?", (gmail_id,))
        return cursor.fetchone() is not None

def save_email(email_data: Dict[str, Any]):
    """Enregistre un e-mail traité dans la base de données."""
    if config.DRY_RUN:
        print(f"[SIMULATION BDD] Enregistrement en base de l'e-mail : {email_data['gmail_id']}")
        return
    with get_connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO processed_emails 
                (gmail_id, subject, sender, received_date, category, summary, action_required, link, summarized_and_sent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                email_data["gmail_id"],
                email_data["subject"],
                email_data["sender"],
                email_data["received_date"],
                email_data["category"],
                email_data.get("summary", ""),
                email_data.get("action_required", ""),
                email_data.get("link", ""),
                0  # Non envoyé par défaut
            ))
            conn.commit()
        except sqlite3.IntegrityError:
            # Déjà présent
            pass

def get_unsent_urgent_emails() -> List[Dict[str, Any]]:
    """Récupère tous les e-mails urgents/importants qui n'ont pas encore été résumés."""
    with get_connection() as conn:
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("""
            SELECT * FROM processed_emails 
            WHERE category = 'urgent' AND summarized_and_sent = 0
            ORDER BY processed_at ASC
        """)
        return [dict(row) for row in cursor.fetchall()]

def mark_emails_as_sent(gmail_ids: List[str]):
    """Marque une liste d'e-mails comme ayant été résumés et envoyés."""
    if not gmail_ids:
        return
    if config.DRY_RUN:
        print(f"[SIMULATION BDD] Marquage de {len(gmail_ids)} e-mails comme résumés/envoyés")
        return
    with get_connection() as conn:
        cursor = conn.cursor()
        placeholders = ",".join("?" for _ in gmail_ids)
        cursor.execute(f"""
            UPDATE processed_emails 
            SET summarized_and_sent = 1 
            WHERE gmail_id IN ({placeholders})
        """, gmail_ids)
        conn.commit()

def save_sent_summary(content: str, email_count: int):
    """Enregistre l'envoi d'un nouveau résumé WhatsApp."""
    if config.DRY_RUN:
        print(f"[SIMULATION BDD] Sauvegarde du résumé envoyé ({email_count} e-mails)")
        return
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO sent_summaries (content, email_count, sent_at)
            VALUES (?, ?, ?)
        """, (content, email_count, datetime.now().isoformat()))
        conn.commit()

def get_last_summary_date() -> Optional[datetime]:
    """Récupère la date du dernier résumé envoyé."""
    with get_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT sent_at FROM sent_summaries ORDER BY sent_at DESC LIMIT 1")
        row = cursor.fetchone()
        if row:
            # Gère les formats de date ISO
            date_str = row[0]
            try:
                return datetime.fromisoformat(date_str)
            except ValueError:
                # Fallback si format différent
                return datetime.strptime(date_str.split(".")[0], "%Y-%m-%dT%H:%M:%S")
        return None

def should_send_summary(interval_days: int = 3) -> bool:
    """Détermine si un nouveau résumé doit être envoyé par rapport au dernier envoi."""
    last_sent = get_last_summary_date()
    if last_sent is None:
        # Aucun résumé n'a jamais été envoyé, on envoie s'il y a des e-mails
        return True
    
    # Vérifie si l'intervalle de temps est dépassé
    return datetime.now() - last_sent >= timedelta(days=interval_days)

# Initialisation automatique au chargement du module
init_db()
