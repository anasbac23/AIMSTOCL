
# interface/dashboard.py
from pathlib import Path
import pandas as pd
import streamlit as st

# --- imports projet ---
from src.pipeline import Pipeline
from src.data_loader import load_from_disk, validate_catalogue, validate_sales
from src.inventory import project_stock_curve
from src.summary_report import export_global_summary

# exports (Excel optionnel)
try:
    from src.export_tools import export_forecasts_csv, export_product_pdf, export_excel
    HAS_EXPORT_XLSX = True
except Exception:
    from src.export_tools import export_forecasts_csv, export_product_pdf
    export_excel = None  # type: ignore
    HAS_EXPORT_XLSX = False

PROJECT_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_DIR / "data"


# -------------------- STYLE (CSS) --------------------
def inject_css():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700&display=swap');

        html, body, [class*="css"]  {
          font-family: 'Inter', system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif;
        }

        :root{
          --primary:#3B82F6;
          --bg:#F8FAFC;
          --card:#FFFFFF;
          --text:#0F172A;
          --muted:#64748B;
          --warning:#F59E0B;
          --success:#16A34A;
          --danger:#EF4444;
          --shadow:0 10px 30px rgba(2,6,23,0.06);
          --radius:14px;
        }

        .main, .block-container { background: var(--bg); }

        /* HERO */
        .hero {
          background: linear-gradient(135deg, #EFF6FF 0%, #FFFFFF 100%);
          border:1px solid #E5E7EB;
          border-radius: var(--radius);
          padding: 22px 22px;
          box-shadow: var(--shadow);
        }
        .hero-title{ font-size: 1.4rem; font-weight: 700; color: var(--text); margin:0; }
        .hero-sub{ color: var(--muted); margin-top: 6px; }

        /* CARD */
        .card{
          background: var(--card);
          border: 1px solid #E5E7EB;
          border-radius: var(--radius);
          padding: 18px 16px;
          box-shadow: var(--shadow);
          transition: transform .15s ease, box-shadow .15s ease;
        }
        .card:hover{ transform: translateY(-2px); box-shadow: 0 12px 28px rgba(2,6,23,.08); }

        /* KPI */
        .kpi { display: flex; flex-direction: column; gap:6px; }
        .kpi .label{ color: var(--muted); font-size: .85rem; }
        .kpi .value{ color: var(--text); font-size: 1.4rem; font-weight: 700; }

        /* CHIP alerte */
        .chip{
          display:inline-flex; align-items:center; gap:8px;
          background: #FEF3C7; color:#92400E;
          border:1px solid #FDE68A; border-radius:999px;
          padding:6px 12px; font-weight:600; font-size:.9rem;
        }
        .dot{ width:8px; height:8px; border-radius:50%; background:#F59E0B; animation: pulse 1.6s infinite; }
        @keyframes pulse{ 0%{transform:scale(.9); opacity:.8} 50%{transform:scale(1.2); opacity:1} 100%{transform:scale(.9); opacity:.8} }

        /* Boutons doux */
        .stButton>button, .stDownloadButton>button {
          border-radius: 12px !important;
          border: 1px solid #DBEAFE !important;
          background: #EEF2FF !important;
          color: #1E293B !important;
          padding: 8px 14px !important;
          transition: all .15s ease !important;
        }
        .stButton>button:hover, .stDownloadButton>button:hover {
          transform: translateY(-1px) !important;
          box-shadow: 0 10px 22px rgba(59,130,246,.15) !important;
          background: #E0EAFF !important;
        }

        /* dataframes arrondies */
        .stDataFrame { border-radius: var(--radius); overflow:hidden; box-shadow: var(--shadow); }
        </style>
        """,
        unsafe_allow_html=True,
    )


# -------------------- HELPERS --------------------
def _fmt_date(dt: pd.Timestamp | None) -> str:
    return dt.strftime("%d %b %Y") if isinstance(dt, pd.Timestamp) else "—"


# Fallback si first_date_below n'existe pas dans inventory.py (compat v1)
try:
    from src.inventory import first_date_below as _first_date_below

    def first_date_below(stock_current: float, df_fc: pd.DataFrame, threshold: float):
        return _first_date_below(stock_current, df_fc, threshold)
except Exception:

    def first_date_below(stock_current: float, df_fc: pd.DataFrame, threshold: float):
        proj = project_stock_curve(stock_current, df_fc)
        below = proj[proj["stock_proj"] < threshold]
        return None if below.empty else pd.to_datetime(below["ds"].min())


# -------------------- APP --------------------
def app():
    # ⚠️ NE PAS appeler st.set_page_config ici (il est dans main.py)
    inject_css()

    # HERO
    st.markdown(
        """
        <div class="hero">
          <div style="display:flex;align-items:center;gap:14px;">
            <div style="font-size:22px">📦</div>
            <div>
              <h1 class="hero-title">AIMStock — Vue simple</h1>
              <div class="hero-sub">Décisions claires, dates réalistes, sans courbes ni jargon.</div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.write("")

    # --------- Sidebar (réglages concrets) ---------
    st.sidebar.header("⚙️ Réglages")
    horizon = st.sidebar.slider("Horizon de prévision (sem.)", 1, 12, 4)
    limit_products = st.sidebar.slider("Produits à traiter (Top‑N)", 10, 300, 50)
    lead_time = st.sidebar.slider("Délai d'approvisionnement (sem.)", 1.0, 8.0, 2.0, 0.5)
    cover_weeks = st.sidebar.slider("Couverture cible (sem.)", 1.0, 6.0, 3.0, 0.5)
    use_disk = st.sidebar.checkbox("Lire les CSV depuis le dossier data/", value=True)

    # --------- Session ---------
    if "pipe" not in st.session_state:
        st.session_state.pipe = None
    if "selected_pid" not in st.session_state:
        st.session_state.selected_pid = None

    # --------- Chargement des données ---------
    with st.expander("📥 Charger des données", expanded=True):
        c1, c2 = st.columns(2)
        with c1:
            up_cat = st.file_uploader("Catalogue (CSV)", type="csv", key="cat")
        with c2:
            up_sales = st.file_uploader("Ventes (CSV)", type="csv", key="sales")

        if st.button("🚀 Lancer / Mettre à jour l’analyse"):
            try:
                # Compat v2 (paramètres) -> fallback v1 (horizon seul)
                try:
                    pipe = Pipeline(
                        horizon_weeks=horizon,
                        lead_time_weeks=lead_time,
                        service_z=1.28,
                        cover_weeks=cover_weeks,
                        rank_by="qty",
                    )
                except TypeError:
                    pipe = Pipeline(horizon_weeks=horizon)

                if use_disk:
                    catalogue, ventes = load_from_disk(DATA_DIR)
                else:
                    if not up_cat or not up_sales:
                        st.error("Charge les deux CSV **ou** coche 'Lire depuis le dossier data/'.")
                        st.stop()
                    catalogue = pd.read_csv(up_cat)
                    ventes = pd.read_csv(up_sales, parse_dates=["Date"])
                    validate_catalogue(catalogue)
                    validate_sales(ventes)

                pipe.run_from_data(catalogue, ventes, limit_products)
                st.session_state.pipe = pipe
                st.toast(
                    f"Analyse terminée — {getattr(pipe, 'n_products_forecasted', 0)} produits prévus ✅",
                    icon="✅",
                )
            except Exception as e:
                st.exception(e)

    pipe = st.session_state.pipe
    if not pipe:
        st.info("Charge tes fichiers (ou utilise le dossier data/) puis clique sur **Lancer / Mettre à jour**.")
        return

    rec_all = getattr(pipe, "recommendations", pd.DataFrame())

    # --------- BANDEAU : Alerte multi‑produits ---------
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown('<div class="chip"><span class="dot"></span> Alerte multi‑produits</div>', unsafe_allow_html=True)
    st.write("")
    c1, c2, c3 = st.columns([1, 1, 2])
    if rec_all is not None and not rec_all.empty:
        nb_alertes = int((rec_all["risque_statut"].isin(["Risque élevé", "Rupture"])).sum())
        total_cmd = float(rec_all["qty_reco"].sum())
        with c1:
            st.markdown(
                f'<div class="kpi"><div class="label">Produits en alerte</div><div class="value">{nb_alertes}</div></div>',
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                f'<div class="kpi"><div class="label">Total à commander (unités)</div><div class="value">{total_cmd:.0f}</div></div>',
                unsafe_allow_html=True,
            )
        # Top 3 actions
        top3 = rec_all.sort_values(["risque_code", "point_commande"], ascending=[False, False]).head(3)
        with c3:
            st.write("**Actions prioritaires (Top 3)**")
            for _, row in top3.iterrows():
                label = f"➡️ {row['Produit_ID']} • Commander {row['qty_reco']:.0f} u. ({row['risque_statut']})"
                if st.button(label, key=f"pick_{row['Produit_ID']}"):
                    st.session_state.selected_pid = row["Produit_ID"]
                    st.toast(f"Fiche {row['Produit_ID']} ouverte", icon="🧾")
    else:
        st.info("Aucune alerte pour le moment.")
    st.markdown("</div>", unsafe_allow_html=True)
    st.write("")

    # --------- FICHE PRODUIT (simple, sans courbes) ---------
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### 🧾 Fiche produit")
    if getattr(pipe, "forecasts", pd.DataFrame()).empty:
        st.warning("Aucune prévision disponible. Relance l’analyse avec plus de produits.")
        st.markdown("</div>", unsafe_allow_html=True)
        st.stop()

    # filtres
    cats = sorted(pipe.weekly["Categorie"].dropna().unique().tolist())
    sel_cats = st.multiselect("Catégories", options=cats, default=cats)
    ids_cat = pipe.weekly[pipe.weekly["Categorie"].isin(sel_cats)]["Produit_ID"].unique().tolist()
    all_ids = sorted([pid for pid in pipe.forecasts["Produit_ID"].unique().tolist() if pid in ids_cat])

    # recherche
    search = st.text_input("🔎 Recherche (ID ou nom)").strip().lower()
    if search:
        match_ids = set([pid for pid in all_ids if search in str(pid).lower()])
        names = (
            pipe.weekly[pipe.weekly["Produit_ID"].isin(all_ids)]
            .groupby("Produit_ID")["Nom_Produit"]
            .first()
        )
        match_ids.update([pid for pid, nom in names.items() if search in str(nom).lower()])
        all_ids = sorted(list(match_ids))

    # sélection dirigée par le bandeau
    default_index = 0 if all_ids else None
    if st.session_state.selected_pid and st.session_state.selected_pid in all_ids:
        default_index = all_ids.index(st.session_state.selected_pid)
    pid = st.selectbox("Produit", options=all_ids, index=default_index)
    if not pid:
        st.info("Aucun produit correspond aux filtres.")
        st.markdown("</div>", unsafe_allow_html=True)
        st.stop()

    # données produit
    df_fc = pipe.get_forecast(pid).sort_values("ds")
    df_hist = (
        pipe.weekly[pipe.weekly["Produit_ID"] == pid]
        .sort_values("Date")[["Date", "Quantite_Vendue", "Stock_Avant_Vente", "Prix_Unitaire", "Nom_Produit", "Categorie"]]
    )
    m_row = rec_all[rec_all["Produit_ID"] == pid]
    if m_row.empty:
        st.warning("Pas de recommandation (historique trop court ?).")
        st.markdown("</div>", unsafe_allow_html=True)
        st.stop()
    m = m_row.iloc[0]

    # infos lisibles
    info = df_hist.iloc[-1] if not df_hist.empty else None
    nom = str(info["Nom_Produit"]) if info is not None else pid
    cat = str(info["Categorie"]) if info is not None else "—"
    prix = float(info["Prix_Unitaire"]) if info is not None else 0.0

    g1, g2, g3, g4 = st.columns(4)
    with g1:
        st.markdown(f'<div class="kpi"><div class="label">Nom</div><div class="value">{nom}</div></div>', unsafe_allow_html=True)
    with g2:
        st.markdown(f'<div class="kpi"><div class="label">Catégorie</div><div class="value">{cat}</div></div>', unsafe_allow_html=True)
    with g3:
        st.markdown(f'<div class="kpi"><div class="label">Prix unitaire</div><div class="value">{prix:.2f}</div></div>', unsafe_allow_html=True)
    with g4:
        st.markdown(f'<div class="kpi"><div class="label">Statut</div><div class="value">{str(m.get("risque_statut","—"))}</div></div>', unsafe_allow_html=True)

    h1, h2, h3 = st.columns(3)
    with h1:
        st.markdown(f'<div class="kpi"><div class="label">Stock actuel</div><div class="value">{m.get("stock_current",0):.0f} u.</div></div>', unsafe_allow_html=True)
    with h2:
        st.markdown(f'<div class="kpi"><div class="label">À commander maintenant</div><div class="value">{m.get("qty_reco",0):.0f} u.</div></div>', unsafe_allow_html=True)
    with h3:
        st.markdown(f'<div class="kpi"><div class="label">Seuil d’alerte</div><div class="value">{m.get("point_commande",0):.0f} u.</div></div>', unsafe_allow_html=True)

    # dates utiles
    date_rupture = first_date_below(float(m.get("stock_current", 0)), df_fc, threshold=0.0)
    date_sous_R = first_date_below(float(m.get("stock_current", 0)), df_fc, threshold=float(m.get("point_commande", 0)))

    st.write("---")
    st.markdown("#### 📅 Planning simple")
    today = pd.Timestamp.today().normalize()
    default_delivery = today + pd.Timedelta(days=int(lead_time * 7))
    next_delivery = st.date_input("Prochaine livraison (estimée)", value=default_delivery, format="DD/MM/YYYY")

    with st.expander("🧠 Pourquoi commander ?", expanded=True):
        st.write(
            f"""
- **Demande proche** : sur les prochaines **{int(lead_time)} semaines**, les ventes prévues vont **consommer** le stock.
- **Seuil d’alerte** : on garde un **niveau de sécurité** pour éviter d’être juste.
- **Action conseillée** : **commander {m.get('qty_reco',0):.0f} unités maintenant**.
- **Dates** :
  - Sous le **seuil** : **{_fmt_date(date_sous_R)}**
  - Risque de **rupture** : **{_fmt_date(date_rupture)}**
  - **Prochaine livraison** : **{pd.Timestamp(next_delivery).strftime('%d %b %Y')}**
"""
        )

    # décision simple
    order_by = None
    if date_sous_R:
        order_by = pd.to_datetime(date_sous_R) - pd.Timedelta(days=int(lead_time * 7))
    decision_now = bool(order_by and order_by <= today)
    colA, colB = st.columns([2, 1])
    with colA:
        if decision_now:
            st.success(
                f"📦 **Commander cette semaine** : {m.get('qty_reco',0):.0f} u.  •  à commander **avant** : {_fmt_date(order_by)}"
            )
        else:
            st.info(f"⏳ **Surveiller** • Commander **avant** : {_fmt_date(order_by)}")
    with colB:
        if st.button("📄 Export PDF (ce produit)"):
            pdf_path = export_product_pdf(st.session_state.pipe, pid)
            st.toast("Export PDF généré ✅", icon="📄")
            st.success(f"{pdf_path}" if pdf_path else "Pas de données pour générer le PDF.")

    st.markdown("</div>", unsafe_allow_html=True)
    st.write("")

    # --------- LISTE DES RECOMMANDATIONS ---------
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### ✅ Recommandations (liste claire)")
    rec = rec_all.copy()
    if rec is None or rec.empty:
        st.warning("Aucune recommandation disponible.")
    else:
        show_cols = ["Produit_ID", "stock_current", "demande_LT", "point_commande", "qty_reco", "risque_statut"]
        for c in show_cols:
            if c not in rec.columns:
                rec[c] = 0 if c != "risque_statut" else ""
        rec = rec[show_cols].rename(
            columns={
                "Produit_ID": "Produit",
                "stock_current": "Stock actuel",
                "demande_LT": f"Ventes prévues ({int(lead_time)} sem.)",
                "point_commande": "Seuil d'alerte",
                "qty_reco": "À commander",
                "risque_statut": "Statut",
            }
        ).sort_values(["Statut", "Seuil d'alerte"], ascending=[True, False])
        st.dataframe(rec, use_container_width=True)
    st.markdown("</div>", unsafe_allow_html=True)
    st.write("")

    # --------- EXPORTS ---------
    st.markdown('<div class="card">', unsafe_allow_html=True)
    st.markdown("### 📦 Exports")
    e1, e2, e3 = st.columns(3)
    with e1:
        if st.button("🧾 Export CSV (prévisions)"):
            csv_path = export_forecasts_csv(st.session_state.pipe)
            st.toast("CSV exporté ✅", icon="🧾")
            st.success(f"{csv_path}")
    with e2:
        if st.button("📄 PDF — Résumé global"):
            pdf_path = export_global_summary(st.session_state.pipe)
            st.toast("Résumé PDF exporté ✅", icon="📄")
            st.success(f"{pdf_path}")
    with e3:
        if HAS_EXPORT_XLSX:
            if st.button("📘 Export Excel (multi‑onglets)"):
                xlsx_path = export_excel(st.session_state.pipe)  # type: ignore
                st.toast("Excel exporté ✅", icon="📘")
                st.success(f"{xlsx_path}")
        else:
            st.caption("ℹ️ Pour l’export Excel, ajoute `openpyxl>=3.1` et la fonction `export_excel`.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.caption("AIMStock — Interface claire, couleurs douces, animations légères. Pas de courbes, décisions simples.")
