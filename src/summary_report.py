
# src/summary_report.py
from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.units import cm

EXPORT_DIR = Path(__file__).resolve().parents[1] / "data" / "exports"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

def export_global_summary(pipe) -> str:
    """
    Génère un PDF simple "Résumé quotidien" avec:
      - KPIs globaux (produits analysés, nb en alerte, quantité totale à commander)
      - Top 5 actions (Produit_ID + qty_reco + statut)
    """
    pdf_path = EXPORT_DIR / "resume_global.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=A4)
    width, height = A4

    c.setFont("Helvetica-Bold", 16)
    c.drawString(2*cm, height-2*cm, "AIMStock — Résumé quotidien")

    recos = pipe.recommendations
    total_cmd = float(recos["qty_reco"].sum()) if not recos.empty else 0.0
    nb_risque = int((recos["risque_statut"].isin(["Risque élevé","Rupture"])).sum()) if not recos.empty else 0

    c.setFont("Helvetica", 12)
    c.drawString(2*cm, height-3.5*cm, f"Produits analysés : {len(recos)}")
    c.drawString(2*cm, height-4.2*cm, f"Produits en alerte : {nb_risque}")
    c.drawString(2*cm, height-4.9*cm, f"Quantité totale à commander : {total_cmd:.0f} unités")

    # Top 5 actions
    top5 = recos.sort_values(["risque_code","point_commande"], ascending=[False, False]).head(5)
    y = height-6.5*cm
    c.setFont("Helvetica-Bold", 13)
    c.drawString(2*cm, y, "Top 5 actions :")
    y -= 0.8*cm
    c.setFont("Helvetica", 11)
    for _, row in top5.iterrows():
        c.drawString(2*cm, y, f"- {row['Produit_ID']} : commander {row['qty_reco']:.0f} unités ({row['risque_statut']})")
        y -= 0.6*cm

    c.showPage()
    c.save()
    return str(pdf_path)
