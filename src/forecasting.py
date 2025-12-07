
# src/forecasting.py
import numpy as np
import pandas as pd
from pathlib import Path
from prophet import Prophet
from joblib import dump, load

MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

def _is_intermittent(y: pd.Series, threshold: float = 0.5) -> bool:
    """Heuristique : série intermittente si > threshold de zéros."""
    if len(y) == 0:
        return False
    return (y.values == 0).mean() > threshold

def _croston_forecast(y: np.ndarray, h: int = 4, alpha: float = 0.1) -> np.ndarray:
    """
    Implémentation simple de Croston (demandes intermittentes).
    Retourne un vecteur de h prévisions (constantes).
    """
    y = np.asarray(y, dtype=float)
    n = len(y)
    if n == 0:
        return np.zeros(h)

    # init sur première demande non-nulle si possible
    nz_idx = np.where(y > 0)[0]
    if len(nz_idx) == 0:
        return np.zeros(h)

    a = y[nz_idx[0]]  # niveau (demande non nulle)
    p = nz_idx[0] + 1  # intervalle initial
    q = a / max(p, 1e-6)

    interval_since = 0
    for t in range(nz_idx[0] + 1, n):
        if y[t] > 0:
            a = alpha * y[t] + (1 - alpha) * a
            p = alpha * (interval_since + 1) + (1 - alpha) * p
            interval_since = 0
        else:
            interval_since += 1
        q = a / max(p, 1e-6)

    return np.full(h, q, dtype=float)

class Forecaster:
    """
    Par produit :
      - Prophet si série régulière
      - Croston si série intermittente (ratio de zéros > 50%)
    """
    def __init__(self, horizon_weeks: int = 4, interval: float = 0.90):
        self.horizon_weeks = horizon_weeks
        self.interval = interval
        # models[pid] = {"type": "prophet", "model": Prophet} OU {"type": "croston"}
        self.models: dict[str, dict] = {}

    @staticmethod
    def _prepare_ts(df_prod: pd.DataFrame) -> pd.DataFrame:
        cols = ["Date", "Quantite_Vendue"] + (["Promotion"] if "Promotion" in df_prod.columns else [])
        ts = df_prod.sort_values("Date")[cols].rename(columns={"Date": "ds", "Quantite_Vendue": "y"})
        return ts

    def fit_one(self, df_prod: pd.DataFrame, pid: str):
        ts = self._prepare_ts(df_prod)
        if len(ts) < 6:
            return

        # série intermittente ?
        if _is_intermittent(ts["y"]):
            # Pas de fichier modèle à stocker : Croston est instantané.
            self.models[pid] = {"type": "croston"}
            return

        # Prophet : cache modèle sur disque
        model_path = MODELS_DIR / f"prophet_{pid}.pkl"
        if model_path.exists():
            m = load(model_path)
        else:
            m = Prophet(interval_width=self.interval, weekly_seasonality=True)
            if "Promotion" in ts.columns:
                m.add_regressor("Promotion", mode="additive")
            m.fit(ts)
            dump(m, model_path)

        self.models[pid] = {"type": "prophet", "model": m}

    def predict_one(self, df_prod: pd.DataFrame, pid: str) -> pd.DataFrame:
        if pid not in self.models:
            return pd.DataFrame()

        ts = self._prepare_ts(df_prod)
        model_info = self.models[pid]

        if model_info["type"] == "croston":
            h = self.horizon_weeks
            yhat = _croston_forecast(ts["y"].values, h=h)
            # Générer les dates futures hebdomadaires (lundi)
            last_ds = pd.to_datetime(ts["ds"].max())
            future_ds = pd.date_range(last_ds + pd.offsets.Week(weekday=0), periods=h, freq="W-MON")
            out = pd.DataFrame({
                "ds": future_ds,
                "yhat": yhat,
                "yhat_lower": 0.8 * yhat,
                "yhat_upper": 1.2 * yhat,
            })
            return out

            # Prophet
        m: Prophet = model_info["model"]
        future = m.make_future_dataframe(periods=self.horizon_weeks, freq="W-MON")
        if "Promotion" in ts.columns:
            hist_prom = ts[["ds", "Promotion"]].set_index("ds")
            future = future.join(hist_prom, on="ds")
            future["Promotion"] = future["Promotion"].fillna(0)

        fc = m.predict(future)
        return fc[["ds", "yhat", "yhat_lower", "yhat_upper"]]
