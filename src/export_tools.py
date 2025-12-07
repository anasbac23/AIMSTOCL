
# src/export_tools.py
import os
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm

BASE_DIR = Path(__file__).resolve().parents[1]
EXPORT_DIR = BASE_DIR / "data" / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

def export_forecasts_csv(pipe) -> str:
    path = EXPORT_DIR / "forecasts_export.csv"
    pipe.forecasts.to_csv(path, index=False)
    return str(path)

def export_product_pdf(pipe, pid: str) -> str | None:
    df_hist = pipe.weekly[pipe.weekly["Produit_ID"] == pid].sort_values("Date")
    df_fc = pipe.get_forecast(pid)
    if df_hist.empty or df_fc.empty:
        return None

    # Graph Matplotlib
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.plot(df_hist["Date"], df_hist["Quantite_Vendue"], label="Historique", color="#444")
    ax.plot(pd.to_datetime(df_fc["ds"]), df_fc["yhat"], label="Prévision", color="#1f77b4")
    ax.fill_between(pd.to_datetime(df_fc["ds"]), df_fc["yhat_lower"], df_fc["yhat_upper"],
                    color="#1f77b4", alpha=0.15, label="IC")
    ax.set_title(f"Produit {pid} — Ventes & Prévision")
    ax.set_xlabel("Date"); ax.set_ylabel("Quantité")
    ax.legend(loc="upper left")
    img_path = EXPORT_DIR / f"chart_{pid}.png"
    fig.tight_layout(); fig.savefig(img_path, dpi=150); plt.close(fig)

    # PDF ReportLab
    pdf_path = EXPORT_DIR / f"report_{pid}.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    width, height = A4
    c.setFont("Helvetica-Bold", 16)
    c.drawString(2*cm, height-2*cm, f"AIMStock — Rapport {pid}")
    c.drawImage(str(img_path), 2*cm, height-12*cm, width=17*cm, preserveAspectRatio=True, mask="auto")

    reco_row = pipe.recommendations[pipe.recommendations["Produit_ID"] == pid]
    if not reco_row.empty:
        r = reco_row.iloc[0]
        c.setFont("Helvetica", 11)
        c.drawString(2*cm, 6.2*cm, f"Statut risque: {r.get('risque_statut', '')}")
        c.drawString(2*cm, 5.5*cm, f"Demande future (LT): {r.get('demande_LT', 0):.1f}")
        c.drawString(2*cm, 4.8*cm, f"Point de commande: {r.get('point_commande', 0):.1f}")
        c.drawString(2*cm, 4.1*cm, f"Stock courant: {r.get('stock_current', 0):.1f}")
        c.drawString(2*cm, 3.4*cm, f"Quantité recommandée: {r.get('qty_reco', 0):.1f}")

    c.showPage(); c.save()
    return str(pdf_path)

# ---------- Nouveau : export Excel multi-onglets (optionnel, nécessite openpyxl) ----------
def export_excel(pipe) -> str:
    path = EXPORT_DIR / "aimstock_export.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        if pipe.forecasts is not None and not pipe.forecasts.empty:
            pipe.forecasts.to_excel(writer, sheet_name="forecasts", index=False)
        if pipe.recommendations is not None and not pipe.recommendations.empty:
            pipe.recommendations.to_excel(writer, sheet_name="recommendations", index=False)
        # Alertes
        rec = pipe.recommendations
        if rec is not None and not rec.empty:
            alerts = rec[rec["risque_statut"].isin(["Risque élevé", "Rupture"])].copy()
            alerts.to_excel(writer, sheet_name="alerts", index=False)
        # Segments/Metrics si dispo (déjà mergés dans recommendations)
    return str(path)
