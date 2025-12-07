
# src/inventory.py
import numpy as np
import pandas as pd
from typing import Tuple

# Paramètres par défaut (utilisés si non surchargés)
DEFAULT_LEAD_TIME_WEEKS = 2.0
DEFAULT_SERVICE_Z = 1.28
DEFAULT_COVER_WEEKS = 3.0

def safety_stock(sigma: float, lead_time_weeks: float, z: float) -> float:
    return float(z) * float(sigma) * np.sqrt(max(float(lead_time_weeks), 1e-6))

def demand_lead_time(mu: float, lead_time_weeks: float) -> float:
    return float(mu) * float(lead_time_weeks)

def reorder_point(mu: float, sigma: float, lead_time_weeks: float, z: float) -> float:
    return demand_lead_time(mu, lead_time_weeks) + safety_stock(sigma, lead_time_weeks, z)

def recommend_qty(mu: float, stock_current: float, point_commande: float, cover_weeks: float) -> float:
    need_to_R = max(0.0, point_commande - stock_current)
    cover_need = max(0.0, float(mu) * float(cover_weeks) - stock_current)
    return max(1.0, need_to_R, cover_need)  # tu peux passer à max(0.0, ...) si tu veux autoriser 0

def compute_future_demand_from_forecast(forecasts: pd.DataFrame, pid: str, lead_time_weeks: float) -> float:
    df = forecasts[forecasts["Produit_ID"] == pid].sort_values("ds")
    if df.empty:
        return 0.0
    k = int(np.ceil(lead_time_weeks))
    return float(df.head(k)["yhat"].sum())

def risk_status(stock_current: float, mu: float, sigma: float, future_LT: float, lead_time_weeks: float, z: float) -> Tuple[str, int, float]:
    ss = safety_stock(sigma, lead_time_weeks, z)
    if stock_current >= future_LT + ss:
        return ("OK", 0, stock_current - (future_LT + ss))
    elif stock_current >= future_LT:
        return ("Surveiller", 1, stock_current - future_LT)
    elif stock_current > 0:
        return ("Risque élevé", 2, stock_current - future_LT)
    else:
        return ("Rupture", 3, stock_current - future_LT)

def project_stock_curve(stock_current: float, df_fc: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({"ds": df_fc["ds"].values})
    demand = df_fc["yhat"].fillna(0).values
    cum = np.cumsum(demand)
    out["stock_proj"] = float(stock_current) - cum
    return out

def first_date_below(stock_current: float, df_fc: pd.DataFrame, threshold: float) -> pd.Timestamp | None:
    proj = project_stock_curve(stock_current, df_fc)
    below = proj[proj["stock_proj"] < threshold]
    return None if below.empty else pd.to_datetime(below["ds"].min())

def compute_recommendations(
    weekly_df: pd.DataFrame,
    forecasts: pd.DataFrame,
    lead_time_weeks: float = DEFAULT_LEAD_TIME_WEEKS,
    service_z: float = DEFAULT_SERVICE_Z,
    cover_weeks: float = DEFAULT_COVER_WEEKS,
) -> pd.DataFrame:
    """
    Retourne par Produit_ID :
    mu, sigma, stock_current, demande_future, demande_LT, point_commande, qty_reco,
    risque_statut, risque_code, marge_risque
    """
    stats = (weekly_df.groupby("Produit_ID")["Quantite_Vendue"]
             .agg(mu="mean", sigma="std").reset_index().fillna({"sigma": 0.0}))

    stock_cur = (weekly_df.sort_values(["Produit_ID", "Date"])
                 .groupby("Produit_ID", as_index=False)["Stock_Avant_Vente"].last()
                 .rename(columns={"Stock_Avant_Vente": "stock_current"}))

    out = stats.merge(stock_cur, on="Produit_ID", how="left")

    future_total = (forecasts.groupby("Produit_ID")["yhat"].sum()
                    .reset_index().rename(columns={"yhat": "demande_future"}))
    out = out.merge(future_total, on="Produit_ID", how="left")
    out["demande_future"] = out["demande_future"].fillna(0.0)

    out["demande_LT"] = out.apply(
        lambda r: compute_future_demand_from_forecast(forecasts, r["Produit_ID"], lead_time_weeks), axis=1
    )

    out["point_commande"] = out.apply(
        lambda r: reorder_point(r["mu"], r["sigma"], lead_time_weeks, service_z), axis=1
    )
    out["qty_reco"] = out.apply(
        lambda r: recommend_qty(r["mu"], r["stock_current"], r["point_commande"], cover_weeks), axis=1
    )

    rs = out.apply(lambda r: risk_status(r["stock_current"], r["mu"], r["sigma"], r["demande_LT"], lead_time_weeks, service_z), axis=1)
    out["risque_statut"] = rs.apply(lambda t: t[0])
    out["risque_code"]   = rs.apply(lambda t: t[1])
    out["marge_risque"]  = rs.apply(lambda t: t[2])

    out = out.sort_values(["risque_code", "point_commande"], ascending=[False, False]).reset_index(drop=True)
    return out
