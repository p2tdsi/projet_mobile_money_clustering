# ==============================================================================
# 1. IMPORTATION DES OUTILS (BIBLIOTHÈQUES PYTHON)
# ==============================================================================
import hashlib  # Sert à chiffrer les mots de passe en empreinte SHA-256
import os  # Sert à gérer les dossiers et chemins sur l'ordinateur
import sqlite3  # Sert à créer et manipuler la base de données SQLite
import numpy as np  # Sert à générer des chiffres aléatoires réalistes
import pandas as pd  # Sert à manipuler les données sous forme de tableau
import django
from django.conf import settings
from django.contrib.auth.hashers import make_password

if not settings.configured:
  settings.configure(
      PASSWORD_HASHERS=["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
  )
  django.setup()


# ==============================================================================
# 2. PARAMÈTRES RÉGLABLES DU SCÉNARIO
# ==============================================================================
NOMBRE_TOTAL_CLIENTS = 10000  # Taille totale de la base de données
GRAINE_ALEATOIRE = 42  # Fige le hasard pour obtenir toujours les mêmes chiffres

# Répartition des 5 profils (la somme fait 1.00 soit 100 %)
PROPORTIONS_PROFILS = {
    "Quotidiens": 0.625,  # 62,5 % -> 6 250 clients
    "Commerçants": 0.250,  # 25,0 % -> 2 500 clients
    "Gros transferts occasionnels": 0.100,  # 10,0 % -> 1 000 clients
    "Comptes attaqués": 0.015,  #  1,5 % ->   150 clients
    "Comptes vidés": 0.010,  #  1,0 % ->   100 clients
}
# --- BOUTONS DE RÉGLAGE DU BRUIT ---
PART_BRUIT_NORMAUX = (
    0.04  # 4 % des clients honnêtes ont un comportement atypique
)
PART_PIRATES_DISCRETS = 0.15  # 15 % des pirates sont discrets

# ==============================================================================
# 3. FONCTIONS DE PRÉPARATION
# ==============================================================================
def hacher_mot_de_passe(mot_de_passe):
  """Transforme un mot de passe texte en empreinte sécurisée PBKDF2 avec sel aléatoire."""
  return make_password(mot_de_passe)



def generer_telephones_senegal(nombre):
  """Invente des numéros de téléphone sénégalais à 9 chiffres."""
  prefixes = ["77", "78", "76", "70"]
  choix_pref = np.random.choice(prefixes, size=nombre)
  numeros = np.random.randint(1000000, 9999999, size=nombre)
  return [f"{pref}{num}" for pref, num in zip(choix_pref, numeros)]

def ajouter_bruit(df):
  """Crée la zone grise : honnêtes étourdis et pirates discrets."""
  profils_normaux = [
      "Quotidiens",
      "Commerçants",
      "Gros transferts occasionnels",
  ]
  profils_pirates = ["Comptes attaqués", "Comptes vidés"]

  # Partie 1 : 4 % des clients honnêtes deviennent un peu suspects
  for profil in profils_normaux:
    indices = df[df["vrai_profil"] == profil].index
    nb_atypiques = int(len(indices) * PART_BRUIT_NORMAUX)
    choisis = np.random.choice(indices, size=nb_atypiques, replace=False)
    moitie = nb_atypiques // 2
    df.loc[choisis[:moitie], "erreurs_code"] = np.random.randint(
        2, 4, size=moitie
    )
    df.loc[choisis[moitie:], "changement_tel_sim"] = 1

  # Partie 2 : 15 % des pirates deviennent discrets
  for profil in profils_pirates:
    indices = df[df["vrai_profil"] == profil].index
    nb_discrets = int(len(indices) * PART_PIRATES_DISCRETS)
    choisis = np.random.choice(indices, size=nb_discrets, replace=False)
    df.loc[choisis, "erreurs_code"] = np.random.randint(0, 2, size=nb_discrets)
    df.loc[choisis, "nb_retraits_1h"] = np.random.randint(
        0, 3, size=nb_discrets
    )

  return df


def generer_donnees_clients():
  """Génère les 10 000 clients avec leurs 8 variables explicatives."""
  np.random.seed(GRAINE_ALEATOIRE)
  liste_clients = []

  # Boucle sur chacun des 5 profils du dictionnaire
  for profil, part in PROPORTIONS_PROFILS.items():
    n = int(NOMBRE_TOTAL_CLIENTS * part)

    # --- PROFIL 1 : Clients quotidiens (Honnêtes, petits montants) ---
    if profil == "Quotidiens":
      nb_transferts = np.random.randint(1, 5, size=n)
      montant_moyen = np.random.randint(1000, 15000, size=n)
      montant_max = montant_moyen * np.random.uniform(1.2, 2.5, size=n)
      nb_retraits_1h = np.random.choice(list((0, 1)), size=n, p=[0.88, 0.12])
      nb_destinataires = np.random.randint(1, 4, size=n)
      erreurs_code = np.random.choice(list((0, 1)), size=n, p=[0.96, 0.04])
      changement_tel = np.random.choice(list((0, 1)), size=n, p=[0.98, 0.02])
      anciennete = np.random.randint(12, 48, size=n)

    # --- PROFIL 2 : Commerçants (Très actifs + gros virements fournisseurs) ---
    elif profil == "Commerçants":
      nb_transferts = np.random.randint(15, 50, size=n)
      montant_moyen = np.random.randint(1000, 15000, size=n)
      montant_max = np.random.randint(50000, 500000, size=n)
      nb_retraits_1h = np.random.choice(
          list((0, 1, 2)), size=n, p=[0.65, 0.25, 0.10]
      )
      nb_destinataires = np.random.randint(10, 40, size=n)
      erreurs_code = np.random.choice(list((0, 1)), size=n, p=[0.96, 0.04])
      changement_tel = np.random.choice(list((0, 1)), size=n, p=[0.98, 0.02])
      anciennete = np.random.randint(12, 60, size=n)

    # --- PROFIL 3 : Gros transferts occasionnels (Honnêtes, cas limites) ---
    elif profil == "Gros transferts occasionnels":
      nb_transferts = np.random.randint(1, 3, size=n)
      montant_moyen = np.random.randint(150000, 500000, size=n)
      montant_max = montant_moyen * np.random.uniform(1.1, 1.8, size=n)
      nb_retraits_1h = np.random.choice(list((0, 1)), size=n, p=[0.80, 0.20])
      nb_destinataires = np.random.randint(1, 4, size=n)
      erreurs_code = np.random.choice(list((0, 1)), size=n, p=[0.95, 0.05])
      changement_tel = np.random.choice(list((0, 1)), size=n, p=[0.97, 0.03])
      anciennete = np.random.randint(18, 60, size=n)

    # --- PROFIL 4 : Comptes attaqués (Tentative d'intrusion en cours) ---
    elif profil == "Comptes attaqués":
      nb_transferts = np.random.randint(1, 6, size=n)
      montant_moyen = np.random.randint(2000, 25000, size=n)
      montant_max = montant_moyen * np.random.uniform(1.5, 3.0, size=n)
      nb_retraits_1h = np.random.choice(
          list((0, 1, 2)), size=n, p=[0.50, 0.30, 0.20]
      )
      nb_destinataires = np.random.randint(1, 5, size=n)
      erreurs_code = np.random.randint(4, 10, size=n)
      changement_tel = np.random.choice(list((0, 1)), size=n, p=[0.60, 0.40])
      anciennete = np.random.randint(6, 48, size=n)

    # --- PROFIL 5 : Comptes vidés (Piratage avéré en cours de vidage) ---
    elif profil == "Comptes vidés":
      nb_transferts = np.random.randint(5, 15, size=n)
      montant_moyen = np.random.randint(3000, 20000, size=n)
      montant_max = np.random.randint(100000, 400000, size=n)
      nb_retraits_1h = np.random.randint(3, 7, size=n)
      nb_destinataires = np.random.randint(4, 12, size=n)
      erreurs_code = np.random.randint(3, 8, size=n)
      changement_tel = np.random.choice(list((0, 1)), size=n, p=[0.10, 0.90])
      anciennete = np.random.randint(3, 48, size=n)

    # Assemblage des données de chaque client du groupe
    for i in range(n):
      liste_clients.append({
          "nb_transferts_jour": int(nb_transferts[i]),
          "montant_moyen": int(montant_moyen[i]),
          "montant_max": int(montant_max[i]),
          "nb_retraits_1h": int(nb_retraits_1h[i]),
          "nb_destinataires": int(nb_destinataires[i]),
          "erreurs_code": int(erreurs_code[i]),
          "changement_tel_sim": int(changement_tel[i]),
          "anciennete_mois": int(anciennete[i]),
          "vrai_profil": profil,
      })

  # Création du tableau Pandas et mélange aléatoire des 10 000 lignes
  df = pd.DataFrame(liste_clients)
  df = ajouter_bruit(df)  # Application du bruit avant le mélange
  df = df.sample(frac=1, random_state=GRAINE_ALEATOIRE).reset_index(drop=True)

  # Ajout des identifiants (CLI_00001 à CLI_10000) et des téléphones
  df.insert(0, "id_client", [f"CLI_{i+1:05d}" for i in range(len(df))])
  df.insert(1, "telephone", generer_telephones_senegal(len(df)))

  # Colonnes de résultats vides pour les Étapes 2 et 3
  df["groupe_nom"] = None
  df["score_risque"] = None
  df["statut_compte"] = "Actif"

  return df


# ==============================================================================
# 4. CRÉATION DE LA BASE DE DONNÉES SQLITE DANS LE DOSSIER 'DB'
# ==============================================================================
def creer_base_sqlite():
  # Repère automatiquement le dossier 'DB' situé à côté de 'scripts'
  dossier_script = os.path.dirname(os.path.abspath(__file__))
  dossier_db = os.path.join(dossier_script, "..", "DB")
  os.makedirs(dossier_db, exist_ok=True)
  chemin_bdd = os.path.join(dossier_db, "mobile_money.db")

  # Création et ouverture du fichier SQLite
  conn = sqlite3.connect(chemin_bdd)
  cursor = conn.cursor()
  cursor.execute("PRAGMA foreign_keys = ON;")

  # Supprimer les tables enfants d'abord, puis les tables parents
  cursor.execute("DROP TABLE IF EXISTS journal_audit;")
  cursor.execute("DROP TABLE IF EXISTS alertes_sms;")
  cursor.execute("DROP TABLE IF EXISTS clients;")
  cursor.execute("DROP TABLE IF EXISTS roles;")

  # 1. Table clients (14 attributs)
  cursor.execute("""
        CREATE TABLE clients (
            id_client TEXT PRIMARY KEY,
            telephone TEXT NOT NULL,
            operateur TEXT NOT NULL DEFAULT 'TerangaPay',
            nb_transferts_jour INTEGER NOT NULL,
            montant_moyen INTEGER NOT NULL,
            montant_max INTEGER NOT NULL,
            nb_retraits_1h INTEGER NOT NULL,
            nb_destinataires INTEGER NOT NULL,
            erreurs_code INTEGER NOT NULL,
            changement_tel_sim INTEGER NOT NULL,
            anciennete_mois INTEGER NOT NULL,
            vrai_profil TEXT NOT NULL,
            groupe_nom TEXT,
            score_risque INTEGER,
            statut_compte TEXT NOT NULL
        );
    """)
  df_clients = generer_donnees_clients()
  df_clients.to_sql("clients", conn, if_exists="append", index=False)

  # 2. Table roles (3 attributs - Vos 2 acteurs avec nom_role)
  cursor.execute("""
        CREATE TABLE roles (
            id_role TEXT PRIMARY KEY,
            mot_de_passe TEXT NOT NULL,
            nom_role TEXT NOT NULL
        );
    """)
  acteurs = [
      ("analyste", hacher_mot_de_passe("Analyste2026!"), "Analyste"),
      ("admin", hacher_mot_de_passe("AdminSecu2026!"), "Administrateur"),
  ]
  cursor.executemany("INSERT INTO roles VALUES (?, ?, ?);", acteurs)

  # 3. Table alertes_sms (5 attributs)
  cursor.execute("""
        CREATE TABLE alertes_sms (
            id_alerte INTEGER PRIMARY KEY AUTOINCREMENT,
            id_client TEXT NOT NULL,
            operateur TEXT NOT NULL DEFAULT 'TerangaPay',
            date_heure TEXT NOT NULL,
            score_risque INTEGER NOT NULL,
            message_sms TEXT NOT NULL,
            FOREIGN KEY (id_client) REFERENCES clients(id_client)
        );
    """)

  # 4. Table journal_audit (6 attributs)
  cursor.execute("""
        CREATE TABLE journal_audit (
            id_log INTEGER PRIMARY KEY AUTOINCREMENT,
            id_role TEXT NOT NULL,
            operateur TEXT NOT NULL DEFAULT 'TerangaPay',
            date_heure TEXT NOT NULL,
            action TEXT NOT NULL,
            hash_precedent TEXT NOT NULL,
            hash_actuel TEXT NOT NULL,
            FOREIGN KEY (id_role) REFERENCES roles(id_role)
        );
    """)

  conn.commit()
  conn.close()
  print(
      f"✅ Succès : Base '{chemin_bdd}' créée avec {NOMBRE_TOTAL_CLIENTS}"
      " clients !"
  )


if __name__ == "__main__":
  creer_base_sqlite()
