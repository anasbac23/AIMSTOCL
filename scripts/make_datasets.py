
# scripts/make_datasets.py
"""
Générateur et convertisseur de datasets pour AIMStock.

Fonctions :
- Purge des anciens fichiers (catalogue/ventes) : --purge --confirm
- Génération synthétique variée : --mode synthetic --variant A|B|C
- Conversion de jeux publics (déjà téléchargés localement) :
    * M5 (Walmart)     : --mode m5        --base <dossier_source>
    * Instacart (2017) : --mode instacart --base <dossier_source>
    * UCI (OnlineRetail): --mode uci      --base <dossier_source>

Sorties :
- data/catalogue.csv
- data/ventes.csv

Exemples :
    # 1) Purger, puis générer un jeu synthétique "variant A" (Frais/Boissons)
    python scripts/make_datasets.py --purge --confirm --mode synthetic --variant A --n-products 500 --n-weeks 24

    # 2) Générer variant B (Cosmétique/Maison) avec +ruptures (stocks bas)
    python scripts/make_datasets.py --mode synthetic --variant B --n-products 400 --n-weeks 20 --stock-level low

    # 3) Convertir M5 (après extraction locale) vers format Aimstock
    python scripts/make_datasets.py --purge --confirm --mode m5 --base data_m5

    # 4) Convertir Instacart (après téléchargement) vers Aimstock
    python scripts/make_datasets.py --purge --confirm --mode instacart --base data_instacart

    # 5) Convertir UCI Online Retail (après téléchargement) vers Aimstock
    python scripts/make_datasets.py --purge --confirm --mode uci --base data_uci
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
import numpy as np
import pandas as pd


# ============ Utilitaires génériques ============
def ensure_out_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def purge_data(out_dir: Path, really: bool = False) -> None:
    """
    Supprime les fichiers catalogue/ventes/exports/models de data/
    (ne supprime PAS tes CSV publics sources).
    """
    if not really:
        print("⚠️  Purge désactivée (utilise --purge --confirm).")
        return
    patterns = [
        "catalogue*.csv",
        "ventes*.csv",
        "exports/*",
    ]
    # On laisse models/ si tu veux conserver les .pkl prophet. Décommente si besoin.
    # patterns.append("../models/*")
    count = 0
    for pat in patterns:
        for p in out_dir.glob(pat):
            try:
                if p.is_file():
                    p.unlink()
                    count += 1
                elif p.is_dir():
                    # supprime récursivement le contenu d'exports/
                    for f in p.glob("**/*"):
                        if f.is_file():
                            f.unlink(missing_ok=True)
                    p.rmdir()
                    count += 1
            except Exception as e:
                print(f"   - Impossible de supprimer {p}: {e}")
    print(f"🧹 Purge terminée : {count} éléments supprimés dans {out_dir.as_posix()}")


def write_standard(catalogue: pd.DataFrame, ventes: pd.DataFrame, out_dir: Path) -> None:
    """
    Écrit sous les noms attendus par data_loader :
    - data/catalogue.csv
    - data/ventes.csv
    """
    ensure_out_dir(out_dir)
    cat_path = out_dir / "catalogue.csv"
    ven_path = out_dir / "ventes.csv"
    catalogue.to_csv(cat_path, index=False)
    ventes.to_csv(ven_path, index=False)
    print(f"✅ Écrit : {cat_path.as_posix()} ({len(catalogue):,} lignes)")
    print(f"✅ Écrit : {ven_path.as_posix()} ({len(ventes):,} lignes)")


# ============ Génération synthétique ============
def gen_variant(name: str,
                cats_cfg: dict,
                n_products=250,
                n_weeks=24,
                start="2025-03-03",
                stock_level: str = "medium",
                seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Génère un dataset synthétique réaliste au format Aimstock :
    catalogue: Produit_ID, Nom_Produit, Categorie, Prix_Unitaire
    ventes: Date, Produit_ID, Nom_Produit, Categorie, Prix_Unitaire, Stock_Avant_Vente, Quantite_Vendue, Promotion
    """

    np.random.seed(seed)
    dates = pd.date_range(pd.Timestamp(start), periods=n_weeks, freq="W-MON")
    rows_cat, rows_sales = [], []

    # Paramètres de niveau de stock (pour créer plus/moins de ruptures)
    if stock_level == "low":
        stock_loc_k = (1.0, 3.0)    # plus bas
        replen_prob_factor = 0.8
    elif stock_level == "high":
        stock_loc_k = (3.0, 7.0)    # plus haut
        replen_prob_factor = 1.2
    else:
        stock_loc_k = (1.5, 5.0)
        replen_prob_factor = 1.0

    cat_keys = list(cats_cfg.keys())
    cat_probs = np.array([cats_cfg[k]["prob"] for k in cat_keys])
    cat_probs = cat_probs / cat_probs.sum()

    for i in range(n_products):
        pid = f"{name}_SKU{i+1:04d}"
        cat = np.random.choice(cat_keys, p=cat_probs)
        price = np.round(np.random.uniform(*cats_cfg[cat]["price_range"]), 2)
        rows_cat.append({
            "Produit_ID": pid,
            "Nom_Produit": f"Produit {pid}",
            "Categorie": cat,
            "Prix_Unitaire": price
        })

        cfg = cats_cfg[cat]
        intermittent = np.random.rand() < cfg["intermittent_prob"]
        base_mu = np.random.uniform(*cfg["mu_range"]) if not intermittent else np.random.uniform(0.3, 2.5)
        stock = int(max(0, np.random.normal(loc=base_mu * np.random.uniform(*stock_loc_k),
                                            scale=base_mu * 0.6)))
        trend = np.random.normal(0, 0.02)

        for t, d in enumerate(dates):
            promo = 1 if np.random.rand() < cfg["promo_prob"] else 0
            season = 1.0 + cfg["season_amp"] * np.sin(2*np.pi*t/cfg["season_period"])
            lam = max(0.1, base_mu * season * (1 + trend*t) * (1 + cfg["promo_boost"] * promo))
            if intermittent:
                qty = 0 if np.random.rand() < 0.60 else int(np.random.poisson(lam))
            else:
                qty = int(np.random.poisson(lam))

            # anomalies (pics)
            if np.random.rand() < cfg["anomaly_prob"]:
                qty = int(qty * np.random.uniform(2.2, 4.0))

            stock_avant = stock
            stock_apres = stock_avant - qty
            replen_prob = cfg["replen_prob"] * replen_prob_factor
            replen = int(np.random.uniform(base_mu*0.7, base_mu*2.2)) if np.random.rand() < replen_prob else 0
            stock = max(0, stock_apres + replen)

            rows_sales.append({
                "Date": d.date(),
                "Produit_ID": pid,
                "Nom_Produit": f"Produit {pid}",
                "Categorie": cat,
                "Prix_Unitaire": price,
                "Stock_Avant_Vente": stock_avant,
                "Quantite_Vendue": qty,
                "Promotion": promo
            })

    catalogue = pd.DataFrame(rows_cat)
    ventes = pd.DataFrame(rows_sales)
    return catalogue, ventes


def build_variant_cfg(variant: str) -> dict:
    variant = variant.upper()
    if variant == "A":
        return {
            "Frais":     {"prob":0.4, "price_range":(3,10), "mu_range":(10,30), "intermittent_prob":0.06,
                          "promo_prob":0.15, "promo_boost":0.35, "season_amp":0.25, "season_period":12,
                          "anomaly_prob":0.04, "replen_prob":0.12},
            "Boissons":  {"prob":0.6, "price_range":(1.5,6), "mu_range":(8,26), "intermittent_prob":0.08,
                          "promo_prob":0.10, "promo_boost":0.30, "season_amp":0.20, "season_period":12,
                          "anomaly_prob":0.04, "replen_prob":0.12},
        }
    if variant == "B":
        return {
            "Cosmetique":{"prob":0.6, "price_range":(6,35), "mu_range":(2,12), "intermittent_prob":0.35,
                          "promo_prob":0.18, "promo_boost":0.45, "season_amp":0.15, "season_period":10,
                          "anomaly_prob":0.05, "replen_prob":0.10},
            "Maison":    {"prob":0.4, "price_range":(4,22), "mu_range":(3,15), "intermittent_prob":0.25,
                          "promo_prob":0.12, "promo_boost":0.30, "season_amp":0.10, "season_period":10,
                          "anomaly_prob":0.04, "replen_prob":0.12},
        }
    # C (par défaut)
    return {
        "Epicerie":  {"prob":1.0, "price_range":(2,14), "mu_range":(6,22), "intermittent_prob":0.10,
                      "promo_prob":0.10, "promo_boost":0.25, "season_amp":0.08, "season_period":12,
                      "anomaly_prob":0.03, "replen_prob":0.15},
    }


# ============ Conversions depuis jeux publics (locaux) ============
def convert_m5(base_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Attend : base_dir/{calendar.csv, sell_prices.csv, sales_train_validation.csv}
    Convertit -> format Aimstock hebdo.
    """
    cal = pd.read_csv(base_dir/"calendar.csv")               # 'd','date','wm_yr_wk',...
    prices = pd.read_csv(base_dir/"sell_prices.csv")         # store_id,item_id,wm_yr_wk,sell_price
    sales  = pd.read_csv(base_dir/"sales_train_validation.csv")

    day_cols = [c for c in sales.columns if c.startswith("d_")]
    sales_long = sales.melt(
        id_vars=[c for c in sales.columns if c not in day_cols],
        value_vars=day_cols, var_name="d", value_name="qty"
    )
    cal_min = cal[["d","date","wm_yr_wk"]]
    sales_long = sales_long.merge(cal_min, on="d", how="left")

    sales_long = sales_long.merge(prices, on=["item_id","store_id","wm_yr_wk"], how="left")
    sales_long["sell_price"] = sales_long["sell_price"].fillna(method="ffill").fillna(method="bfill")

    sales_long["date"] = pd.to_datetime(sales_long["date"])
    sales_long["Date"] = sales_long["date"] - pd.to_timedelta(sales_long["date"].dt.weekday, unit="D")

    grp = (sales_long.groupby(["item_id","store_id","Date"], as_index=False)
                     .agg(Quantite_Vendue=("qty","sum"), Prix_Unitaire=("sell_price","mean")))

    grp = grp.rename(columns={"item_id":"Produit_ID"})
    grp["Produit_ID"] = grp["Produit_ID"].astype(str) + "_" + grp["store_id"].astype(str)
    grp["Nom_Produit"] = grp["Produit_ID"]
    grp["Categorie"] = "M5"
    grp["Promotion"] = 0
    grp.drop(columns=["store_id"], inplace=True)
    grp["Prix_Unitaire"] = grp["Prix_Unitaire"].fillna(grp["Prix_Unitaire"].median())

    def reconstruct_stock(df_pid):
        df_pid = df_pid.sort_values("Date").copy()
        mu = max(1.0, df_pid["Quantite_Vendue"].mean())
        stock = int(max(5, mu * np.random.uniform(2.0, 6.0)))
        stocks = []
        for _, r in df_pid.iterrows():
            stocks.append(stock)
            stock = max(0, stock - int(r["Quantite_Vendue"]))
            if np.random.rand() < 0.15:
                stock += int(max(1, mu*np.random.uniform(0.8, 2.5)))
        df_pid["Stock_Avant_Vente"] = stocks
        return df_pid

    ventes = grp.groupby("Produit_ID", group_keys=False).apply(reconstruct_stock)
    catalogue = (ventes.sort_values("Date")
                 .groupby("Produit_ID", as_index=False)
                 .agg(Nom_Produit=("Nom_Produit","first"),
                      Categorie=("Categorie","first"),
                      Prix_Unitaire=("Prix_Unitaire","last")))
    return catalogue, ventes


def convert_instacart(base_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Attend : base_dir/{orders.csv, order_products__prior.csv, products.csv, departments.csv}
    Convertit -> Aimstock hebdo (dates fictives ordonnées).
    """
    orders = pd.read_csv(base_dir/"orders.csv", usecols=["order_id"])
    op = pd.read_csv(base_dir/"order_products__prior.csv", usecols=["order_id","product_id"])
    products = pd.read_csv(base_dir/"products.csv", usecols=["product_id","product_name","department_id"])
    departments = pd.read_csv(base_dir/"departments.csv")
    dept_map = departments.set_index("department_id")["department"].to_dict()

    op = op.merge(orders, on="order_id", how="left")
    op["Date"] = pd.Timestamp("2024-01-01") + pd.to_timedelta(op["order_id"] % 180, unit="D")
    op["Date"] = op["Date"] - pd.to_timedelta(op["Date"].dt.weekday, unit="D")

    weekly = (op.groupby(["product_id","Date"], as_index=False)
                .size().rename(columns={"size":"Quantite_Vendue"}))

    prod = products.copy()
    prod["Categorie"] = prod["department_id"].map(dept_map)
    prod["Nom_Produit"] = prod["product_name"]
    prod["Produit_ID"] = prod["product_id"].astype(str)

    # Heuristique de prix par département (relative)
    dept_price = prod.groupby("Categorie").size().to_frame("n")
    dept_price["Prix_Unitaire"] = dept_price["n"].rank(method="first")
    dept_price["Prix_Unitaire"] = (dept_price["Prix_Unitaire"] / dept_price["Prix_Unitaire"].max())*15 + 3
    prod = prod.merge(dept_price[["Prix_Unitaire"]], left_on="Categorie", right_index=True, how="left")

    weekly["Produit_ID"] = weekly["product_id"].astype(str)
    df = weekly.merge(prod[["Produit_ID","Nom_Produit","Categorie","Prix_Unitaire"]], on="Produit_ID", how="left")
    df["Promotion"] = 0

    def reconstruct_stock(df_pid):
        df_pid = df_pid.sort_values("Date").copy()
        mu = max(1.0, df_pid["Quantite_Vendue"].mean())
        stock = int(max(5, mu * np.random.uniform(2.0, 6.0)))
        stocks = []
        for _, r in df_pid.iterrows():
            stocks.append(stock)
            stock = max(0, stock - int(r["Quantite_Vendue"]))
            if np.random.rand() < 0.15:
                stock += int(max(1, mu*np.random.uniform(0.8, 2.5)))
        df_pid["Stock_Avant_Vente"] = stocks
        return df_pid

    ventes = df.groupby("Produit_ID", group_keys=False).apply(reconstruct_stock)
    catalogue = (ventes.sort_values("Date")
                 .groupby("Produit_ID", as_index=False)
                 .agg(Nom_Produit=("Nom_Produit","first"),
                      Categorie=("Categorie","first"),
                      Prix_Unitaire=("Prix_Unitaire","last")))
    return catalogue, ventes


def convert_uci(base_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Attend : base_dir/Online Retail.csv
    Convertit -> Aimstock hebdo.
    """
    df = pd.read_csv(base_dir/"Online Retail.csv", encoding="latin1")
    df = df.dropna(subset=["StockCode","Description","Quantity","UnitPrice","InvoiceDate"])
    df["Date"] = pd.to_datetime(df["InvoiceDate"])
    df["Date"] = df["Date"] - pd.to_timedelta(df["Date"].dt.weekday, unit="D")

    weekly = (df.groupby(["StockCode","Date"], as_index=False)
                .agg(Quantite_Vendue=("Quantity","sum"),
                     Prix_Unitaire=("UnitPrice","mean")))
    weekly["Produit_ID"] = weekly["StockCode"].astype(str)
    weekly["Nom_Produit"] = weekly["Produit_ID"]  # tu peux aussi conserver Description si tu veux
    weekly["Categorie"] = "UCI"
    weekly["Promotion"] = 0

    def reconstruct_stock(df_pid):
        df_pid = df_pid.sort_values("Date").copy()
        mu = max(1.0, df_pid["Quantite_Vendue"].mean())
        stock = int(max(5, mu * np.random.uniform(2.0, 6.0)))
        stocks = []
        for _, r in df_pid.iterrows():
            stocks.append(stock)
            stock = max(0, stock - int(r["Quantite_Vendue"]))
            if np.random.rand() < 0.15:
                stock += int(max(1, mu*np.random.uniform(0.8, 2.5)))
        df_pid["Stock_Avant_Vente"] = stocks
        return df_pid

    ventes = weekly.groupby("Produit_ID", group_keys=False).apply(reconstruct_stock)
    catalogue = (ventes.sort_values("Date")
                 .groupby("Produit_ID", as_index=False)
                 .agg(Nom_Produit=("Nom_Produit","first"),
                      Categorie=("Categorie","first"),
                      Prix_Unitaire=("Prix_Unitaire","last")))
    return catalogue, ventes


# ============ CLI ============
def parse_args(argv=None):
    p = argparse.ArgumentParser("make_datasets.py — Générer/convertir des datasets pour AIMStock")
    p.add_argument("--mode", required=True, choices=["synthetic","m5","instacart","uci"],
                   help="Type d’opération : génération synthétique ou conversion d’un jeu public local.")
    p.add_argument("--variant", choices=["A","B","C"], default="A",
                   help="[synthetic] Choix du profil : A (Frais/Boissons) | B (Cosmétique/Maison) | C (Épicerie).")
    p.add_argument("--n-products", type=int, default=500, help="[synthetic] Nombre de produits.")
    p.add_argument("--n-weeks", type=int, default=22, help="[synthetic] Nombre de semaines.")
    p.add_argument("--start", type=str, default="2025-06-02", help="[synthetic] Lundi de départ (YYYY-MM-DD).")
    p.add_argument("--stock-level", choices=["low","medium","high"], default="medium",
                   help="[synthetic] Niveau de stock initial (low = plus de ruptures).")
    p.add_argument("--seed", type=int, default=42, help="[synthetic] Graine aléatoire.")
    p.add_argument("--base", type=str, help="[m5/instacart/uci] Dossier source où sont les CSV publics.")
    p.add_argument("--out", type=str, default="data", help="Dossier de sortie (par défaut: data).")
    p.add_argument("--purge", action="store_true", help="Supprimer les anciens fichiers (catalogue/ventes/exports).")
    p.add_argument("--confirm", action="store_true", help="Confirmer la purge (sécurité).")
    return p.parse_args(argv)


def main():
    args = parse_args()
    out_dir = Path(args.out)
    ensure_out_dir(out_dir)

    # Purge optionnelle
    if args.purge:
        purge_data(out_dir, really=args.confirm)

    # Actions
    if args.mode == "synthetic":
        cfg = build_variant_cfg(args.variant)
        catalogue, ventes = gen_variant(
            name=f"variant{args.variant}",
            cats_cfg=cfg,
            n_products=args.n_products,
            n_weeks=args.n_weeks,
            start=args.start,
            stock_level=args.stock_level,
            seed=args.seed,
        )
        write_standard(catalogue, ventes, out_dir)
        print(f"🎯 Synthetic {args.variant}: {len(catalogue):,} produits, {len(ventes):,} lignes ventes.")

    elif args.mode == "m5":
        if not args.base:
            sys.exit("❌ --base requis (dossier contenant calendar.csv, sell_prices.csv, sales_train_validation.csv).")
        catalogue, ventes = convert_m5(Path(args.base))
        write_standard(catalogue, ventes, out_dir)
        print(f"🎯 M5 converti: {len(catalogue):,} produits, {len(ventes):,} lignes ventes.")

    elif args.mode == "instacart":
        if not args.base:
            sys.exit("❌ --base requis (dossier contenant orders.csv, order_products__prior.csv, products.csv, departments.csv).")
        catalogue, ventes = convert_instacart(Path(args.base))
        write_standard(catalogue, ventes, out_dir)
        print(f"🎯 Instacart converti: {len(catalogue):,} produits, {len(ventes):,} lignes ventes.")

    elif args.mode == "uci":
        if not args.base:
            sys.exit("❌ --base requis (dossier contenant Online Retail.csv).")
