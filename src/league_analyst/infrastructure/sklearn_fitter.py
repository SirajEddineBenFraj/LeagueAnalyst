"""Fits logistic models with scikit-learn."""

from collections.abc import Sequence

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from league_analyst.domain.logistic import LogisticModel


class SklearnFitter:
    def fit(self, rows: Sequence[Sequence[float]], outcomes: Sequence[bool]) -> LogisticModel:
        # Centring is off so that a feature of zero keeps meaning "no advantage".
        scaler = StandardScaler(with_mean=False)
        scaled = scaler.fit_transform(np.asarray(rows, dtype=float))
        fitted = LogisticRegression().fit(scaled, np.asarray(outcomes))
        weights = fitted.coef_[0] / scaler.scale_
        return LogisticModel(float(fitted.intercept_[0]), tuple(float(w) for w in weights))
