# Utilise une image Python légère et stable
FROM python:3.11-slim

# Définit le dossier de travail dans le conteneur
WORKDIR /app

# Empêche Python d'écrire des fichiers .pyc et force l'affichage immédiat des logs
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Installe les dépendances nécessaires
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copie le reste du code de l'application
COPY . .

# Point d'entrée par défaut
ENTRYPOINT ["python", "main.py"]
