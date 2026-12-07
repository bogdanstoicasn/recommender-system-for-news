"""Verificari rapide, fara Recombee si fara date reale: python test_sr.py"""
import pandas as pd

from common import parse_impressions
from evaluate import auc, ndcg_at_10
from load import clicks, estimate_published

behaviors = pd.DataFrame({
    "impression_id": [1, 2],
    "user_id": ["U1", "U1"],
    "time": pd.to_datetime(["2019-11-13 08:00", "2019-11-13 09:00"]),
    "history": ["N1 N2", "N1 N2"],
    "impressions": ["N3-1 N4-0", "N4-1 N5-0"],
})

assert parse_impressions("N4-1 N34-0") == [("N4", 1), ("N34", 0)]

published = estimate_published(behaviors)
assert published["N4"] == pd.Timestamp("2019-11-13 08:00")  # prima afisare, nu a doua
assert "N1" not in published  # doar in istoric -> data necunoscuta

views = {(u, n) for u, n, _ in clicks(behaviors)}
assert views == {("U1", "N1"), ("U1", "N2"), ("U1", "N3"), ("U1", "N4")}  # N5 ignorat -> netrimis

assert auc([1, 0, 0], [3, 2, 1]) == 1.0
assert auc([1, 0, 0], [1, 2, 3]) == 0.0
assert ndcg_at_10([0, 1], [2, 1]) < ndcg_at_10([1, 0], [2, 1]) == 1.0

print("toate verificarile au trecut")
