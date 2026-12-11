from datetime import datetime
import hashlib
import io
import os
import sqlite3
from django.contrib.auth.hashers import check_password
import joblib
import numpy as np
import pandas as pd
from rest_framework.decorators import api_view
from rest_framework.response import Response

# 1. CHEMINS VERS LA BASE SQLITE ET LE MODÈLE IA
DOSSIER_API = os.path.dirname(os.path.abspath(__file__))
CHEMIN_BDD = os.path.join(DOSSIER_API, "..", "..", "..", "DB", "mobile_money.db")
CHEMIN_MODELE = os.path.join(
    DOSSIER_API, "..", "..", "..", "models", "modele_clustering.joblib"
)

CERVEAU_IA = joblib.load(CHEMIN_MODELE)

# 2. FONCTIONS UTILITAIRES
def get_connexion():
  return sqlite3.connect(CHEMIN_BDD)

def masquer_telephone(tel):
  tel_str = str(tel)
  if len(tel_str) >= 9:
    return f"{tel_str[:2]} *** ** {tel_str[-2:]}"
  return "***"

def calculer_score_et_sms(groupe_nom, sim, erreurs, retraits_1h):
  bases = {
      "Quotidiens": 5,
      "Commerçants": 5,
      "Gros transferts occasionnels": 30,
      "Clients atypiques (Changement SIM / Téléphone)": 35,
      "Comptes piratés (Attaqués / Vidés)": 60,
  }
  score = bases.get(groupe_nom, 10)
  if int(sim) == 1:
    score += 10
  score += int(erreurs) * 3
  score += int(retraits_1h) * 3
  score = int(min(score, 100))

  if score > 80:
    sms = (
        "ALERTE URGENTE : Activité critique détectée sur votre compte. Aucun"
        " lien envoyé : appelez le service client officiel. Ne donnez JAMAIS"
        " votre code PIN."
    )
  elif score > 60:
    sms = (
        "PRÉVENTION SÉCURITÉ : Tentatives de code incorrectes détectées."
        " Modifiez votre code dans l'application officielle. Ne communiquez"
        " JAMAIS votre PIN."
    )
  else:
    sms = "Aucune alerte SMS requise."
  return score, sms

def enregistrer_audit(id_role, action, operateur="TerangaPay"):
  conn = get_connexion()
  cur = conn.cursor()
  date_heure = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
  cur.execute(
      "SELECT hash_actuel FROM journal_audit ORDER BY id_log DESC LIMIT 1;"
  )
  dernier = cur.fetchone()
  hash_prec = dernier[0] if dernier else "0" * 64

  texte = f"{id_role}|{date_heure}|{action}|{hash_prec}"
  hash_act = hashlib.sha256(texte.encode("utf-8")).hexdigest()

  cur.execute(
      """
      INSERT INTO journal_audit (id_role, operateur, date_heure, action, hash_precedent, hash_actuel)
      VALUES (?, ?, ?, ?, ?, ?);
      """,
      (id_role, operateur, date_heure, action, hash_prec, hash_act),
  )
  conn.commit()
  conn.close()

# 3. ROUTE 1 : CONNEXION SÉCURISÉE (PBKDF2)
@api_view(["POST"])
def connexion_utilisateur(request):
  identifiant = request.data.get("identifiant", "").strip()
  mot_de_passe = request.data.get("mot_de_passe", "")

  conn = get_connexion()
  cur = conn.cursor()
  cur.execute(
      "SELECT id_role, mot_de_passe, nom_role FROM roles WHERE id_role = ?;",
      (identifiant,),
  )
  acteur = cur.fetchone()
  conn.close()

  if acteur and check_password(mot_de_passe, acteur[1]):
    enregistrer_audit(acteur[0], f"Connexion web réussie ({acteur[2]}).")
    return Response(
        {"succes": True, "id_role": acteur[0], "nom_role": acteur[2]}
    )
  return Response(
      {"succes": False, "message": "Identifiant ou mot de passe incorrect."},
      status=401,
  )

# 4. ROUTE 2 : TABLEAU DE BORD MULTI-OPÉRATEURS (SAAS)
@api_view(["GET"])
def obtenir_dashboard(request):
  operateur = request.GET.get("operateur", "TerangaPay")
  conn = get_connexion()

  cur = conn.cursor()
  cur.execute("SELECT DISTINCT operateur FROM clients;")
  liste_operateurs = [r[0] for r in cur.fetchall()] or ["TerangaPay"]

  df_clients = pd.read_sql_query(
      "SELECT * FROM clients WHERE operateur = ?;", conn, params=(operateur,)
  )
  df_alertes = pd.read_sql_query(
      "SELECT * FROM alertes_sms WHERE operateur = ? ORDER BY score_risque DESC, id_alerte DESC;",
      conn,
      params=(operateur,),
  )
  conn.close()

  kpis = {
      "total_clients": int(len(df_clients)),
      "comptes_pirates": int(
          (df_clients["groupe_nom"] == "Comptes piratés (Attaqués / Vidés)").sum()
      ),
      "alertes_sms": int(len(df_alertes)),
      "comptes_limites": int((df_clients["statut_compte"] == "Limité").sum()),
  }

  repartition = df_clients["groupe_nom"].value_counts().to_dict()

  prioritaires = df_clients[df_clients["score_risque"] > 30].sort_values(
      by="score_risque", ascending=False
  )
  liste_clients = []
  for _, row in prioritaires.head(100).iterrows():
    liste_clients.append({
        "id_client": row["id_client"],
        "operateur": row["operateur"],
        "telephone_masque": masquer_telephone(row["telephone"]),
        "groupe_nom": row["groupe_nom"],
        "score_risque": int(row["score_risque"]),
        "statut_compte": row["statut_compte"],
        "erreurs_code": int(row["erreurs_code"]),
        "changement_tel_sim": int(row["changement_tel_sim"]),
        "nb_retraits_1h": int(row["nb_retraits_1h"]),
        "montant_max": int(row["montant_max"]),
    })

  return Response({
      "operateur_actif": operateur,
      "operateurs_disponibles": liste_operateurs,
      "kpis": kpis,
      "repartition": repartition,
      "clients_prioritaires": liste_clients,
      "alertes_sms": df_alertes.head(100).to_dict(orient="records"),
  })

# 5. ROUTE 3 : SIMULATEUR TEMPS RÉEL (K-MEANS)
@api_view(["POST"])
def predire_client(request):
  donnees = request.data
  features = CERVEAU_IA["features"]

  ligne = pd.DataFrame([{f: float(donnees.get(f, 0)) for f in features}])
  ligne_prep = ligne.copy()
  ligne_prep["montant_moyen"] = np.log1p(ligne_prep["montant_moyen"])
  ligne_prep["montant_max"] = np.log1p(ligne_prep["montant_max"])
  X_scaled = CERVEAU_IA["scaler"].transform(ligne_prep)

  cluster_id = int(CERVEAU_IA["kmeans"].predict(X_scaled)[0])
  groupe_nom = CERVEAU_IA["attribution_noms"][cluster_id]

  score, sms = calculer_score_et_sms(
      groupe_nom,
      donnees.get("changement_tel_sim", 0),
      donnees.get("erreurs_code", 0),
      donnees.get("nb_retraits_1h", 0),
  )

  return Response({
      "groupe_nom": groupe_nom,
      "score_risque": score,
      "message_sms": sms,
  })
# 6. ROUTE 4 : IMPORTATION DE FICHIER CSV OPÉRATEUR (MODE SAAS)
@api_view(["POST"])
def importer_csv_operateur(request):
  fichier = request.FILES.get("fichier")
  operateur = request.data.get("operateur", "Nouvel_Operateur").strip()
  id_role = request.data.get("id_role", "admin")

  if not fichier:
    return Response(
        {"succes": False, "message": "Aucun fichier CSV fourni."}, status=400
    )

  contenu = fichier.read().decode("utf-8")
  df_import = pd.read_csv(io.StringIO(contenu))
  features = CERVEAU_IA["features"]

  colonnes_requises = ["id_client", "telephone"] + features
  manquantes = [c for c in colonnes_requises if c not in df_import.columns]
  if manquantes:
    return Response(
        {
            "succes": False,
            "message": f"Colonnes manquantes dans le CSV : {manquantes}",
        },
        status=400,
    )

  X_prep = df_import[features].copy()
  X_prep["montant_moyen"] = np.log1p(X_prep["montant_moyen"])
  X_prep["montant_max"] = np.log1p(X_prep["montant_max"])
  X_scaled = CERVEAU_IA["scaler"].transform(X_prep)
  clusters = CERVEAU_IA["kmeans"].predict(X_scaled)

  conn = get_connexion()
  cur = conn.cursor()
  cur.execute("DELETE FROM alertes_sms WHERE operateur = ?;", (operateur,))
  cur.execute("DELETE FROM clients WHERE operateur = ?;", (operateur,))

  date_now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
  nb_alertes = 0

  for i, row in df_import.iterrows():
    groupe_nom = CERVEAU_IA["attribution_noms"][int(clusters[i])]
    score, sms = calculer_score_et_sms(
        groupe_nom,
        row["changement_tel_sim"],
        row["erreurs_code"],
        row["nb_retraits_1h"],
    )
    cur.execute(
        """
        INSERT INTO clients (
            id_client, telephone, operateur, nb_transferts_jour, montant_moyen,
            montant_max, nb_retraits_1h, nb_destinataires, erreurs_code,
            changement_tel_sim, anciennete_mois, vrai_profil, groupe_nom,
            score_risque, statut_compte
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Actif');
        """,
        (
            str(row["id_client"]),
            str(row["telephone"]),
            operateur,
            int(row["nb_transferts_jour"]),
            int(row["montant_moyen"]),
            int(row["montant_max"]),
            int(row["nb_retraits_1h"]),
            int(row["nb_destinataires"]),
            int(row["erreurs_code"]),
            int(row["changement_tel_sim"]),
            int(row["anciennete_mois"]),
            str(row.get("vrai_profil", "Import_CSV")),
            groupe_nom,
            score,
        ),
    )

    if score > 60:
      nb_alertes += 1
      cur.execute(
          """
          INSERT INTO alertes_sms (id_client, operateur, date_heure, score_risque, message_sms)
          VALUES (?, ?, ?, ?, ?);
          """,
          (str(row["id_client"]), operateur, date_now, score, sms),
      )

  conn.commit()
  conn.close()

  enregistrer_audit(
      id_role,
      f"Import CSV SaaS pour '{operateur}' ({len(df_import)} clients analysés,"
      f" {nb_alertes} alertes).",
      operateur=operateur,
  )

  return Response({
      "succes": True,
      "operateur": operateur,
      "clients_importes": len(df_import),
      "alertes_generees": nb_alertes,
  })


# 7. ROUTE 5 : LIMITER / RÉACTIVER UN COMPTE (RÉSERVÉ À L'ADMINISTRATEUR)
@api_view(["POST"])
def changer_statut_compte(request):
  id_role = request.data.get("id_role", "")
  id_client = request.data.get("id_client", "")
  nouveau_statut = request.data.get("nouveau_statut", "Limité")
  operateur = request.data.get("operateur", "TerangaPay")

  if id_role != "admin":
    enregistrer_audit(
        id_role or "inconnu",
        f"Tentative non autorisée de modifier le statut du compte {id_client}.",
        operateur=operateur,
    )
    return Response(
        {
            "succes": False,
            "message": "Accès refusé : action réservée à l'Administrateur.",
        },
        status=403,
    )

  conn = get_connexion()
  cur = conn.cursor()
  cur.execute(
      "UPDATE clients SET statut_compte = ? WHERE id_client = ? AND operateur ="
      " ?;",
      (nouveau_statut, id_client, operateur),
  )
  conn.commit()
  conn.close()

  enregistrer_audit(
      "admin",
      f"Changement de statut du compte {id_client} ({operateur}) ->"
      f" '{nouveau_statut}'.",
      operateur=operateur,
  )
  return Response({"succes": True, "nouveau_statut": nouveau_statut})


# 8. ROUTE 6 : JOURNAL D'AUDIT ET CONTRÔLE D'INTÉGRITÉ SHA-256
@api_view(["GET"])
def obtenir_et_verifier_audit(request):
  conn = get_connexion()
  cur = conn.cursor()
  cur.execute("SELECT * FROM journal_audit ORDER BY id_log ASC;")
  lignes = cur.fetchall()
  conn.close()

  hash_attendu = "0" * 64
  integrite_valide = True
  message_integrite = (
      f"Intégrité cryptographique 100 % valide ({len(lignes)} entrées"
      " vérifiées)."
  )
  logs_formates = []

  for ligne in lignes:
    id_log, id_role, operateur, date_heure, action, hash_prec, hash_act = ligne
    texte = f"{id_role}|{date_heure}|{action}|{hash_attendu}"
    recalcul = hashlib.sha256(texte.encode("utf-8")).hexdigest()

    if hash_prec != hash_attendu or hash_act != recalcul:
      integrite_valide = False
      message_integrite = (
          f"ALERTE FALSIFICATION : chaîne SHA-256 rompue à la ligne #{id_log} !"
      )

    hash_attendu = hash_act
    logs_formates.append({
        "id_log": id_log,
        "id_role": id_role,
        "operateur": operateur,
        "date_heure": date_heure,
        "action": action,
        "hash_precedent": hash_prec,
        "hash_actuel": hash_act,
    })

  logs_formates.reverse()

  return Response({
      "integrite_valide": integrite_valide,
      "message_integrite": message_integrite,
      "logs": logs_formates,
  })
