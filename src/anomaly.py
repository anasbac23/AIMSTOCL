
import pandas as pd
from sklearn.ensemble import IsolationForest
import numpy as np

def detect_anomalies(weekly_df: pd.DataFrame) -> pd.DataFrame:
    """
    Ajoute une colonne binaire 'is_anomaly' par Produit_ID.
    - Si historique >= 8 points : IsolationForest
    - Sinon : fallback Z-score (|x - mu| > 3*sigma)
    """
    out = weekly_df.copy()
    out["is_anomaly"] = 0
    for pid, grp in out.groupby("Produit_ID"):
        grp = grp.sort_values("Date")
        q = grp["Quantite_Vendue"].astype(float)

        if len(grp) < 8:
            mu = q.mean()
            sigma = q.std(ddof=0)
            if sigma and sigma > 0:
                mask = (q > mu + 3 * sigma) | (q < mu - 3 * sigma)
                out.loc[grp.index, "is_anomaly"] = mask.astype(int)
            continue

        X = q.values.reshape(-1, 1)
        model = IsolationForest(n_estimators=100, contamination=0.08, random_state=42)
        y = model.fit_predict(X)  # -1 anomalie, 1 normal
        out.loc[grp.index, "is_anomaly"] = (y == -1).astype(int)
    return out
