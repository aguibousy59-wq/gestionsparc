# GestiMat — Gestion du Parc Informatique
## Application Flask + SQLite + Export Excel

---

## 📦 Installation

```bash
# 1. Créer un environnement virtuel
python -m venv venv

# 2. Activer l'environnement
source venv/bin/activate        # Linux / macOS
venv\Scripts\activate           # Windows

# 3. Installer les dépendances
pip install -r requirements.txt

# 4. Lancer l'application
python app.py
```

Ouvrir dans le navigateur : **http://localhost:5000**

---

## 🔐 Connexion par défaut

| Champ       | Valeur       |
|-------------|--------------|
| Identifiant | `admin`      |
| Mot de passe| `Admin@2024` |

> ⚠️ Changer le mot de passe après la première connexion.

---

## 🗂️ Matériels gérés

Laptop · Desktop · Téléphone portable · Chargeur · Scanner · Imprimante ·
Câble HDMI · Casque · Kit antivol · Sac · Clavier · Souris · Moniteur/Écran ·
Webcam · Câble réseau · Hub USB · Disque dur externe · Clé USB · Routeur ·
Switch réseau · Batterie de secours · Adaptateur · Autre

---

## ✨ Fonctionnalités

- ✅ Inventaire complet avec code auto-généré
- ✅ Affectation aux employés + historique des mouvements
- ✅ Filtres multi-critères (catégorie, statut, état, recherche)
- ✅ Tableau de bord avec graphiques
- ✅ **Export Excel** : Inventaire complet, Résumé par catégorie, Liste par employé
- ✅ Authentification admin (admin / superadmin)
- ✅ Gestion des administrateurs (superadmin uniquement)

---

## 📁 Structure

```
app/
├── app.py              # Application principale Flask
├── requirements.txt    # Dépendances Python
├── materiels.db        # Base SQLite (auto-créée)
└── templates/
    ├── base.html
    ├── login.html
    ├── dashboard.html
    ├── materiels.html
    ├── ajouter_materiel.html
    ├── editer_materiel.html
    ├── detail_materiel.html
    ├── employes.html
    ├── ajouter_employe.html
    ├── admins.html
    └── ajouter_admin.html
```
