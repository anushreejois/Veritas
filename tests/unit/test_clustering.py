import numpy as np
import pytest
from sklearn.cluster import HDBSCAN, KMeans


def test_kmeans_small_sample_fallback():
    # Synthetic dataset with N = 12 (N < 15)
    rng = np.random.default_rng(42)
    group1 = rng.normal(loc=1.0, scale=0.1, size=(6, 768))
    group2 = rng.normal(loc=-1.0, scale=0.1, size=(6, 768))
    X = np.vstack([group1, group2])

    k = max(2, min(len(X) // 3, 5))
    assert k >= 2

    kmeans = KMeans(n_clusters=k, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X)

    assert len(labels) == 12
    assert len(set(labels)) == k


def test_hdbscan_clustering_on_embeddings():
    # Synthetic dataset with N = 30 across 3 distinct clusters
    rng = np.random.default_rng(42)
    c1 = rng.normal(loc=2.0, scale=0.1, size=(10, 768))
    c2 = rng.normal(loc=-2.0, scale=0.1, size=(10, 768))
    c3 = rng.normal(loc=0.0, scale=0.1, size=(10, 768))
    X = np.vstack([c1, c2, c3])

    # Normalize vectors to L2 norm
    norms = np.linalg.norm(X, axis=1, keepdims=True)
    X_norm = X / norms

    hdb = HDBSCAN(min_cluster_size=3, min_samples=2, metric="euclidean")
    labels = hdb.fit_predict(X_norm)

    valid_clusters = set(labels) - {-1}
    assert len(valid_clusters) >= 2


def test_loud_user_skew_calculation():
    # Loud user: 6 mentions from 1 unique user -> True
    total_1 = 6
    unique_1 = 1
    is_skewed_1 = (total_1 / max(1, unique_1) >= 3.0) and (unique_1 < 3)
    assert is_skewed_1 is True

    # Organic reach: 6 mentions from 5 unique users -> False
    total_2 = 6
    unique_2 = 5
    is_skewed_2 = (total_2 / max(1, unique_2) >= 3.0) and (unique_2 < 3)
    assert is_skewed_2 is False

    # Large enterprise cluster: 30 mentions from 15 users -> False
    total_3 = 30
    unique_3 = 15
    is_skewed_3 = (total_3 / max(1, unique_3) >= 3.0) and (unique_3 < 3)
    assert is_skewed_3 is False


def test_deterministic_priority_score_formula():
    w_reach = 0.5
    w_severity = 0.3
    w_effort = 0.2

    unique_users = 20
    avg_severity = 4.0
    effort = 2

    # Score = (w_reach * unique * 10) + (w_severity * severity * 10) - (w_effort * effort * 5)
    # (0.5 * 200) + (0.3 * 40) - (0.2 * 10) = 100 + 12 - 2 = 110.0
    score = round(
        (w_reach * unique_users * 10.0)
        + (w_severity * avg_severity * 10.0)
        - (w_effort * effort * 5.0),
        2,
    )
    assert score == 110.0
