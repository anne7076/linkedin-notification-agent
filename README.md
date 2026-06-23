# 🤖 Agent de Tri des Notifications LinkedIn & Résumés WhatsApp

Cet agent intelligent basé sur **LangGraph** automatise la gestion des e-mails de notifications LinkedIn reçus sur Gmail. Il les classe par catégorie de priorité via l'API **Gemini**, les range automatiquement dans des dossiers (libellés) Gmail dédiés pour désencombrer votre boîte de réception, et vous envoie un résumé des notifications urgentes directement sur **WhatsApp** tous les 3 jours.

---

## Table des matières
1. [Fonctionnalités](#-fonctionnalités)
2. [Architecture du Graphe (LangGraph)](#-architecture-du-graphe-langgraph)
3. [Prérequis et Installation Locale](#-prérequis-et-installation-locale)
4. [Configuration des API et Clés](#-configuration-des-api-et-clés)
    * [Gmail API (`credentials.json`)](#1-gmail-api-credentialsjson)
    * [Twilio WhatsApp Sandbox](#2-twilio-whatsapp-sandbox)
    * [Clé API Gemini](#3-clé-api-gemini)
5. [Configuration du fichier `.env`](#-configuration-du-fichier-env)
6. [Exécution du Projet](#-exécution-du-projet)
    * [Exécution Locale (Python)](#option-a--exécution-locale-python)
    * [Exécution via Docker & Docker Compose](#option-b--exécution-via-docker--docker-compose)
7. [Gestion de la Robustesse et des Quotas](#-gestion-de-la-robustesse-et-des-quotas)

---

## ✨ Fonctionnalités
* **Batch-Fetching** : Récupère les détails des e-mails en lots de 10 requêtes maximum pour éviter la limite `Too many concurrent requests` de l'API Gmail.
* **Classification IA Intelligente** : Analyse le sujet, l'expéditeur et le contenu de chaque e-mail pour le trier par pertinence en un seul appel structuré (Gemini 3.1 Flash-Lite).
* **Batch-Modify Gmail** : Déplace les e-mails traités et les archive en lots optimisés, réduisant de 90% le nombre d'appels API d'écriture.
* **Sécurité Anti-fuite Docker** : Un fichier `.dockerignore` empêche l'intégration accidentelle de vos clés secrètes, bases de données ou jetons d'accès dans les couches d'image Docker.
* **Retry avec Backoff Exponentiel** : Gère proprement les erreurs de limites de quotas (`429 RESOURCE_EXHAUSTED`) avec 4 tentatives progressives avant d'arrêter le flux sans perte de données.

---

## Architecture du Graphe (LangGraph)

L'agent est modélisé sous la forme d'un graphe d'état séquentiel :

```mermaid
graph TD
    START --> fetch_emails[1. Récupération des e-mails Gmail]
    fetch_emails --> classify_emails[2. Classification par lots Gemini]
    classify_emails --> process_actions[3. Rangement Gmail & Enregistrement BDD]
    process_actions --> check_and_send_summary[4. Vérification et Envoi Résumé WhatsApp]
    check_and_send_summary --> END
```

---

## 💻 Prérequis et Installation Locale

### 1. Cloner le dépôt
```bash
git clone https://github.com/anne7076/linkedin-notification-agent.git
cd linkedin-notification-agent
```

### 2. Créer et activer l'environnement virtuel Python

```bash
python -m venv venv

# Sur Windows (PowerShell) :
.\venv\Scripts\Activate.ps1

# Sur macOS/Linux :
source venv/bin/activate
```

### 3. Installer les dépendances

```bash
pip install -r requirements.txt
```

---

## 🔑 Configuration des API et Clés

### 1. Gmail API (`credentials.json`)
L'agent a besoin des accès OAuth pour lire, ranger et archiver vos e-mails.
1. Allez sur la [Google Cloud Console](https://console.cloud.google.com/).
2. Créez un nouveau projet.
3. Recherchez **Gmail API** et cliquez sur **Activer**.
4. Configurez l'**Écran de consentement OAuth** (Type *Externe*, ajoutez votre adresse e-mail en tant qu'utilisateur de test).
5. Allez dans **Identifiants** -> **Créer des identifiants** -> **ID client OAuth** (Sélectionnez *Application de bureau*).
6. Téléchargez le fichier JSON contenant vos identifiants, renommez-le en **`credentials.json`** et déposez-le dans le dossier `data/`.

### 2. Twilio WhatsApp Sandbox
L'agent utilise Twilio pour vous envoyer le résumé.
1. Créez un compte gratuit sur [Twilio](https://www.twilio.com/).
2. Allez dans la section **Develop** -> **Messaging** -> **Try it out** -> **Send a WhatsApp Message**.
3. Associez votre numéro de téléphone personnel à la Sandbox WhatsApp en envoyant le code indiqué (ex: `join XXXX`) au numéro Twilio Sandbox.
4. Notez votre **Account SID**, **Auth Token** et le numéro de la Sandbox Twilio.

### 3. Clé API Gemini
1. Connectez-vous sur [Google AI Studio](https://aistudio.google.com/).
2. Cliquez sur **Get API Key** et créez une clé API.
3. Copiez cette clé.

---

## ⚙️ Configuration du fichier `.env`

Créez un fichier `.env` à la racine du projet à partir de l'exemple fourni :

```bash
cp .env.example .env
```

Remplissez les variables dans le `.env`.
---

## 🚀 Exécution du Projet

### Option A : Exécution Locale (Python)

1. **Première exécution (Authentification Gmail)** :
   Exécutez l'agent une première fois pour accorder les droits d'accès à l'API Gmail :
   ```bash
   python main.py
   ```
   *Une fenêtre de navigateur s'ouvrira. Connectez-vous avec votre compte Gmail de test pour générer le jeton d'accès sécurisé.*
   *Les données persistantes (`token.json` et la base SQLite `agent_storage.db`) seront stockées de manière isolée dans le dossier `data/`.*

2. **Désactiver le mode simulation (Exécution Réelle)** :
   ```bash
   python main.py --no-dry-run
   ```

3. **Forcer l'envoi du résumé WhatsApp immédiat** :
   ```bash
   python main.py --force-summary
   ```

---

### Option B : Exécution via Docker & Docker Compose

**Volume unique** : Seul le dossier `./data` (qui contient la base de données, `token.json` et `credentials.json`) est monté.

1. **Construire l'image Docker** :
   ```bash
   docker compose build
   ```

2. **Lancer le conteneur pour la première authentification** :
   La première fois, l'interactivité (`stdin` et `tty`) est requise pour copier le lien d'autorisation de l'API Gmail :
   ```bash
   docker compose run --rm linkedin-agent
   ```
   *Suivez le lien généré pour vous authentifier, puis collez le code de retour dans le terminal.*

3. **Lancer l'agent en mode réel (sans simulation)** :
   ```bash
   docker compose run --rm linkedin-agent --no-dry-run
   ```

4. **Forcer le résumé immédiat via Docker** :
   ```bash
   docker compose run --rm linkedin-agent --force-summary
   ```

---

## 🛡️ Gestion de la Robustesse et des Quotas

* **Retry automatique** : En cas de code d'erreur `429` (Quota dépassé sur le modèle d'IA gratuit), l'agent attend et réessaye automatiquement jusqu'à 4 fois avec un délai exponentiel progressif (`5s`, `10s`, `20s`).
* **Isolation transactionnelle** : Si le quota est épuisé et que le retry échoue, l'erreur est propagée. Les étapes suivantes (Base de données, écriture Gmail et WhatsApp) sont sautées pour s'assurer que vous ne manquiez aucun e-mail lors de la prochaine exécution saine.
