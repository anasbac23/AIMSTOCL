
from pathlib import Path
import pandas as pd

CAT_EXPECTED = {"Produit_ID","Nom_Produit","Categorie","Prix_Unitaire"}
SALES_EXPECTED = {
    "Date","Produit_ID","Nom_Produit","Categorie","Prix_Unitaire",
    "Stock_Avant_Vente","Quantite_Vendue","Promotion"
}

def validate_catalogue(df: pd.DataFrame):
    if not CAT_EXPECTED.issubset(df.columns):
        raise ValueError(f"Colonnes manquantes dans le catalogue: {CAT_EXPECTED - set(df.columns)}")

def validate_sales(df: pd.DataFrame):
    if not SALES_EXPECTED.issubset(df.columns):
        raise ValueError(f"Colonnes manquantes dans ventes: {SALES_EXPECTED - set(df.columns)}")

def load_from_disk(data_dir: Path):
    cat_path = None
    sales_path = None
    # tolère noms "catalogue.csv" OU "catalogue_produits_500.csv"
    for name in ("catalogue.csv","catalogue_produits_500.csv"):
        p = data_dir / name
        if p.exists(): cat_path = p; break
    for name in ("ventes.csv","ventes_500_produits_5_mois_hebdo.csv"):
        p = data_dir / name
        if p.exists(): sales_path = p; break
    if not cat_path or not sales_path:
        raise FileNotFoundError("Placez vos CSV dans data/ (catalogue & ventes).")
    catalogue = pd.read_csv(cat_path)
    ventes = pd.read_csv(sales_path, parse_dates=["Date"])
    validate_catalogue(catalogue)
    validate_sales(ventes)
    return catalogue, ventes
