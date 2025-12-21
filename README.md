
# AIMSTOCK

> **Application d’aide à la décision pour le réassort et la gestion prédictive des stocks** — UI **Streamlit**, traitement **Python**, prévisions **Prophet/Croston**, détection d’anomalies **IsolationForest**, recommandations d’inventaire (SS, PC, Qreco) et exports (CSV, PDF, Excel). citeturn6search1



## 🧭 Aperçu

**AIMSTOCK** transforme des **historiques de ventes hebdomadaires** (quantité, stock, prix, promo) en **actions de commande claires** : prévision de la demande, détection des risques, calcul du **Stock de Sécurité (SS)**, **Point de Commande (PC)**, **Quantité Recommandée (Qreco)**, et génération d’exports (CSV, PDF par produit, Excel multi‑onglets, résumé global PDF). 

**Cas d’usage** : réduction des ruptures, amélioration de la disponibilité produit, priorisation des actions à forte valeur, accélération de la prise de décision. 

---

## ✨ Fonctionnalités

- **Import CSV** (schéma validé) et préparation des données. 
- **Visualisations** : tendance hebdo, segmentation **ABC/XYZ**.
- **Prévisions automatiques** : **Prophet** (saisonnalité hebdo, intervalle 90 %, régresseur **Promotion**) ou **Croston** (séries intermittentes), avec backtest 4 semaines (**MAE**, **RMSE**, **MAPE** → ★/★★/★★★).
- **Anomalies** : **IsolationForest** + **Z‑score** pour historiques courts. citeturn6search1
- **Inventaire** : calcul **SS**, **Demande_LT**, **PC**, **Qreco**, statut **OK / Surveiller / Risque / Rupture**. 
- **Exports** : CSV des prévisions, **PDF produit**, **Excel** (forecasts, recommendations, alerts), **Résumé global PDF** (KPIs + Top‑actions). 
- **Interface** : filtres (horizon, LT, couverture, Top‑N, catégories), recherche, bandeau d’alertes, fiche produit.

---

## 📂 Architecture

- **Interface** : `interface/dashboard.py` (**Streamlit**).
- **Pipeline** : `src/pipeline.py` (agrégation → anomalies → segmentation → forecasting → recommandations → métriques). 
- **Forecasting** : `src/forecasting.py` (**Prophet ↔ Croston + cache joblib**). 
- **Anomalies** : `src/anomaly.py`. 
- **Inventaire** : `src/inventory.py`. 
- **Chargement/Validation** : `src/data_loader.py`. 
- **Exports** : `src/export_tools.py`. 
- **Résumé** : `src/summary_report.py`. 
- **Entrée** : `main.py`. 

---

## 🧮 Règles de gestion (inventaire)

- **Stock de Sécurité** : `SS = z × σ × LT`. 
- **Demande pendant le délai** : `Demande_LT = μ × LT`. 
- **Point de Commande** : `PC = Demande_LT + SS`.
- **Quantité recommandée** : `Qreco = max(1, PC − Stock, μ × Couverture − Stock)`. 
**Décision** : *Commander si* `Stock ≤ PC` et **prioriser** selon **marge** et **urgence**. 

---

## 🔢 Choix du modèle de prévision

- **Croston** si > 50 % de zéros (séries intermittentes). 
- **Prophet** sinon : saisonnalité hebdo, intervalle 90 %, régresseur **Promotion**
- **Backtest (Prophet)** sur 4 semaines : **MAE**, **RMSE**, **MAPE** + fiabilité (★/★★/★★★). 

---

## 🗂️ Segmentation ABC/XYZ

- **ABC** : importance business (A très important, B moyen, C faible). 
- **XYZ** : variabilité (X stable, Y variable, Z très variable). 

**Impact** : plus la variabilité **Z** est forte → augmenter **z** (niveau de service) et **couverture** ; un produit **A** est prioritaire. Exemples : AX/AY (couverture 2–3 sem), AZ (3–4 sem), CX (minimale). 

---

## 🧪 Données d’entrée (CSV)

- Ventes **hebdomadaires** : **quantité**, **stock**, **prix**, **promotion** (schéma validé dans l’outil). 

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

> Le projet utilise **Streamlit** pour l’interface et **Python 3.x** avec des librairies scientifiques (**pandas**, **numpy**, **Prophet**, **scikit‑learn**, **matplotlib**, **reportlab**, **openpyxl**, **joblib**, etc.). 

---

## 📤 Exports & Reporting

- **CSV** des prévisions, **PDF produit** (graphiques + PC/Qreco/statut), **Excel** multi‑onglets (forecasts, recommendations, alerts), **Résumé global PDF** (KPIs + Top‑actions). 

---

## 🛣️ Roadmap (extraits)

- Tuning avancé des modèles, meilleure gestion des intermittences, optimisation des coûts, **MLOps & observabilité** (plateforme scalable, robuste, orientée ROI). 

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

- **Anas Galai Zar** (LSI‑A3 G1) — Mainteneur principal. 

