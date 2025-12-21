
# AIMSTOCK

> **Application d’aide à la décision pour le réassort et la gestion prédictive des stocks** — UI **Streamlit**, traitement **Python**, prévisions **Prophet/Croston**, détection d’anomalies **IsolationForest**, recommandations d’inventaire (SS, PC, Qreco) et exports (CSV, PDF, Excel). citeturn6search1

[![Statut](https://img.shields.io/badge/status-en%20développement-yellow.svg)](#)
[![Langage](https://img.shields.io/badge/langage-Python-3776AB.svg)](#)
[![UI](https://img.shields.io/badge/UI-Streamlit-ff4b4b.svg)](#)

---

## 🧭 Aperçu

**AIMSTOCK** transforme des **historiques de ventes hebdomadaires** (quantité, stock, prix, promo) en **actions de commande claires** : prévision de la demande, détection des risques, calcul du **Stock de Sécurité (SS)**, **Point de Commande (PC)**, **Quantité Recommandée (Qreco)**, et génération d’exports (CSV, PDF par produit, Excel multi‑onglets, résumé global PDF). citeturn6search1

**Cas d’usage** : réduction des ruptures, amélioration de la disponibilité produit, priorisation des actions à forte valeur, accélération de la prise de décision. citeturn6search1

---

## ✨ Fonctionnalités

- **Import CSV** (schéma validé) et préparation des données. citeturn6search1
- **Visualisations** : tendance hebdo, segmentation **ABC/XYZ**. citeturn6search1
- **Prévisions automatiques** : **Prophet** (saisonnalité hebdo, intervalle 90 %, régresseur **Promotion**) ou **Croston** (séries intermittentes), avec backtest 4 semaines (**MAE**, **RMSE**, **MAPE** → ★/★★/★★★). citeturn6search1
- **Anomalies** : **IsolationForest** + **Z‑score** pour historiques courts. citeturn6search1
- **Inventaire** : calcul **SS**, **Demande_LT**, **PC**, **Qreco**, statut **OK / Surveiller / Risque / Rupture**. citeturn6search1
- **Exports** : CSV des prévisions, **PDF produit**, **Excel** (forecasts, recommendations, alerts), **Résumé global PDF** (KPIs + Top‑actions). citeturn6search1
- **Interface** : filtres (horizon, LT, couverture, Top‑N, catégories), recherche, bandeau d’alertes, fiche produit. citeturn6search1

---

## 📂 Architecture

- **Interface** : `interface/dashboard.py` (**Streamlit**). citeturn6search1
- **Pipeline** : `src/pipeline.py` (agrégation → anomalies → segmentation → forecasting → recommandations → métriques). citeturn6search1
- **Forecasting** : `src/forecasting.py` (**Prophet ↔ Croston + cache joblib**). citeturn6search1
- **Anomalies** : `src/anomaly.py`. citeturn6search1
- **Inventaire** : `src/inventory.py`. citeturn6search1
- **Chargement/Validation** : `src/data_loader.py`. citeturn6search1
- **Exports** : `src/export_tools.py`. citeturn6search1
- **Résumé** : `src/summary_report.py`. citeturn6search1
- **Entrée** : `main.py`. citeturn6search1

---

## 🧮 Règles de gestion (inventaire)

- **Stock de Sécurité** : `SS = z × σ × LT`. citeturn6search1
- **Demande pendant le délai** : `Demande_LT = μ × LT`. citeturn6search1
- **Point de Commande** : `PC = Demande_LT + SS`. citeturn6search1
- **Quantité recommandée** : `Qreco = max(1, PC − Stock, μ × Couverture − Stock)`. citeturn6search1

**Décision** : *Commander si* `Stock ≤ PC` et **prioriser** selon **marge** et **urgence**. citeturn6search1

---

## 🔢 Choix du modèle de prévision

- **Croston** si > 50 % de zéros (séries intermittentes). citeturn6search1
- **Prophet** sinon : saisonnalité hebdo, intervalle 90 %, régresseur **Promotion**, cache : `models/prophet_{pid}.pkl`. citeturn6search1

**Backtest (Prophet)** sur 4 semaines : **MAE**, **RMSE**, **MAPE** + fiabilité (★/★★/★★★). citeturn6search1

---

## 🗂️ Segmentation ABC/XYZ

- **ABC** : importance business (A très important, B moyen, C faible). citeturn6search1
- **XYZ** : variabilité (X stable, Y variable, Z très variable). citeturn6search1

**Impact** : plus la variabilité **Z** est forte → augmenter **z** (niveau de service) et **couverture** ; un produit **A** est prioritaire. Exemples : AX/AY (couverture 2–3 sem), AZ (3–4 sem), CX (minimale). citeturn6search1

---

## 🧪 Données d’entrée (CSV)

- Ventes **hebdomadaires** : **quantité**, **stock**, **prix**, **promotion** (schéma validé dans l’outil). citeturn6search1

---

## 🖥️ Installation & Lancement

> **Sans environnement virtuel** si tu préfères :

```bash
# 1) Cloner
git clone https://github.com/anasbac23/AIMSTOCL.git
cd AIMSTOCL

# 2) Installer les dépendances
python -m pip install -r requirements.txt

# 3) Lancer l’application (UI Streamlit)
streamlit run main.py
```

> Le projet utilise **Streamlit** pour l’interface et **Python 3.x** avec des librairies scientifiques (**pandas**, **numpy**, **Prophet**, **scikit‑learn**, **matplotlib**, **reportlab**, **openpyxl**, **joblib**, etc.). citeturn6search1

---

## 📤 Exports & Reporting

- **CSV** des prévisions, **PDF produit** (graphiques + PC/Qreco/statut), **Excel** multi‑onglets (forecasts, recommendations, alerts), **Résumé global PDF** (KPIs + Top‑actions). citeturn6search1

---

## 🛣️ Roadmap (extraits)

- Tuning avancé des modèles, meilleure gestion des intermittences, optimisation des coûts, **MLOps & observabilité** (plateforme scalable, robuste, orientée ROI). citeturn6search1

---

## 🤝 Contribuer

1. Fork
2. Branche `feature/xxx`
3. PR (description, tests, mise à jour de la doc)

---

## 🧑‍⚖️ Licence

Ajoute un fichier `LICENSE` (MIT/Apache‑2.0) pour clarifier l’usage.

---

## 👤 Auteur

- **Anas Galai Zar** (LSI‑A3 G1) — Mainteneur principal. citeturn6search1

