
# src/pipeline.py
import pandas as pd
import numpy as np
from .forecasting import Forecaster
from .anomaly import detect_anomalies
from .inventory import compute_recommendations

def _abc_xyz(weekly: pd.DataFrame) -> pd.DataFrame:
    """Retourne DataFrame: Produit_ID | seg_abc | seg_xyz | segment"""
    ca = weekly.groupby("Produit_ID")["CA"].sum().reset_index().rename(columns={"CA": "CA_total"})
    ca = ca.sort_values("CA_total", ascending=False)
    ca["cum_pct"] = ca["CA_total"].cumsum() / ca["CA_total"].sum()
    ca["seg_abc"] = pd.cut(ca["cum_pct"], bins=[0, 0.2, 0.5, 1.0], labels=["A", "B", "C"], include_lowest=True)

    stats = (weekly.groupby("Produit_ID")["Quantite_Vendue"]
             .agg(mu="mean", sigma="std").reset_index().fillna({"sigma": 0.0}))
    stats["cv"] = stats.apply(lambda r: (r["sigma"] / r["mu"]) if r["mu"] and r["mu"] > 0 else np.inf, axis=1)
    # Seuils simples : X <= 0.10 ; Y <= 0.25 ; Z > 0.25 (tu peux les ajuster)
    stats["seg_xyz"] = pd.cut(stats["cv"], bins=[-np.inf, 0.10, 0.25, np.inf], labels=["X", "Y", "Z"])

    out = ca[["Produit_ID", "seg_abc"]].merge(stats[["Produit_ID", "seg_xyz"]], on="Produit_ID", how="left")
    out["segment"] = out["seg_abc"].astype(str) + out["seg_xyz"].astype(str)
    return out

class Pipeline:
    def __init__(
        self,
        horizon_weeks: int = 4,
        lead_time_weeks: float = 2.0,
        service_z: float = 1.28,
        cover_weeks: float = 3.0,
        rank_by: str = "qty",  # "qty" ou "ca"
    ):
        self.horizon_weeks = horizon_weeks
        self.lead_time_weeks = lead_time_weeks
        self.service_z = service_z
        self.cover_weeks = cover_weeks
        self.rank_by = rank_by

        self.catalogue = None
        self.ventes = None
        self.weekly = None
        self.forecaster = None
        self.forecasts = None
        self.recommendations = None
        self.metrics = None
        self.segments = None
        self.n_products_forecasted = 0

    def _rank_products(self, weekly: pd.DataFrame, limit_products: int) -> list[str]:
        if self.rank_by == "ca":
            totals = weekly.groupby("Produit_ID")["CA"].sum().sort_values(ascending=False)
        else:
            totals = weekly.groupby("Produit_ID")["Quantite_Vendue"].sum().sort_values(ascending=False)
        return list(totals.index[:limit_products])

    def _backtest_last4(self, df_p: pd.DataFrame, fc_hist: pd.DataFrame) -> dict:
        """
        Petites métriques sur les 4 dernières semaines observées
        (si Prophet, on exploite yhat sur l’historique ; sinon on skip).
        """
        try:
            # fc_hist doit contenir toute l'historique avec yhat (Prophet)
            df = df_p.sort_values("Date").copy()
            df["ds"] = pd.to_datetime(df["Date"])
            merged = df[["ds", "Quantite_Vendue"]].merge(
                fc_hist[["ds", "yhat"]],
                on="ds", how="inner"
            ).dropna()
            tail = merged.tail(4)
            if len(tail) == 0:
                return {}
            y = tail["Quantite_Vendue"].values.astype(float)
            yh = tail["yhat"].values.astype(float)
            err = y - yh
            mae = float(np.abs(err).mean())
            rmse = float(np.sqrt((err ** 2).mean()))
            mape = float((np.abs(err) / np.maximum(1e-6, y)).mean()) * 100.0
            reliability = "★★★" if mape <= 20 else ("★★" if mape <= 40 else "★")
            return {"mae_4w": mae, "rmse_4w": rmse, "mape_4w": mape, "reliability": reliability}
        except Exception:
            return {}

    def run_from_data(self, catalogue: pd.DataFrame, ventes: pd.DataFrame, limit_products: int = 50) -> None:
        self.catalogue, self.ventes = catalogue, ventes

        df = self.ventes.copy().sort_values(["Produit_ID", "Date"])
        df["Quantite_Vendue"] = df["Quantite_Vendue"].fillna(0).astype(int)
        df["Stock_Avant_Vente"] = df["Stock_Avant_Vente"].ffill()
        df["CA"] = df["Quantite_Vendue"] * df["Prix_Unitaire"]

        # Hebdo + anomalies
        self.weekly = (df.groupby(["Produit_ID", "Nom_Produit", "Categorie", "Date"], as_index=False)
                         .agg({"Quantite_Vendue": "sum", "Stock_Avant_Vente": "last",
                               "Prix_Unitaire": "last", "Promotion": "max", "CA": "sum"}))
        self.weekly = detect_anomalies(self.weekly)

        # Segmentation
        self.segments = _abc_xyz(self.weekly)

        # Produits à traiter (top N par qty ou CA)
        product_ids = self._rank_products(self.weekly, limit_products)

        # Forecasting
        self.forecaster = Forecaster(horizon_weeks=self.horizon_weeks)
        results = []
        metrics_rows = []

        for pid in product_ids:
            df_p_all = self.weekly[self.weekly["Produit_ID"] == pid][["Date", "Quantite_Vendue", "Promotion", "is_anomaly"]]
            df_p = df_p_all[df_p_all["is_anomaly"] == 0].drop(columns=["is_anomaly"])
            if len(df_p) < 6:
                continue

            # fit
            self.forecaster.fit_one(df_p, pid)

            # predict (futur)
            fc_future = self.forecaster.predict_one(df_p, pid)
            if not fc_future.empty:
                fc_future["Produit_ID"] = pid
                results.append(fc_future)

            # backtest rapide (si Prophet, en reprenant prédictions sur l’historique)
            # On tente d’obtenir yhat sur l'historique : pour Prophet, m.predict(future) inclut l'histo
            fc_hist = None
            try:
                # recréer un fc sur tout l'historique (periods=0)
                # astuce : Prophet: future=make_future_dataframe(0) → yhat sur histo
                from prophet import Prophet  # safe import
                model_info = self.forecaster.models.get(pid, {})
                if model_info.get("type") == "prophet":
                    m = model_info.get("model")
                    ts = self.forecaster._prepare_ts(df_p)
                    hist = m.predict(ts[["ds"]])
                    fc_hist = hist[["ds", "yhat"]]
            except Exception:
                fc_hist = None

            metrics = self._backtest_last4(df_p, fc_hist) if fc_hist is not None else {}
            metrics_rows.append({"Produit_ID": pid, **metrics})

        self.forecasts = pd.concat(results, ignore_index=True) if results else pd.DataFrame()
        self.n_products_forecasted = int(self.forecasts["Produit_ID"].nunique()) if not self.forecasts.empty else 0
        self.metrics = pd.DataFrame(metrics_rows)

        # Recommandations (avec paramètres supply-chain)
        self.recommendations = compute_recommendations(
            self.weekly, self.forecasts,
            lead_time_weeks=self.lead_time_weeks,
            service_z=self.service_z,
            cover_weeks=self.cover_weeks,
        )

        # Joindre segmentation et métriques dans recommandations
        if self.segments is not None and not self.segments.empty:
            self.recommendations = self.recommendations.merge(self.segments, on="Produit_ID", how="left")
        if self.metrics is not None and not self.metrics.empty:
            self.recommendations = self.recommendations.merge(self.metrics, on="Produit_ID", how="left")

    def get_forecast(self, pid: str) -> pd.DataFrame:
        if self.forecasts is None or self.forecasts.empty:
            return pd.DataFrame()
        return self.forecasts[self.forecasts["Produit_ID"] == pid]
