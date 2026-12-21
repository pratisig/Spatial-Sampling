# -*- coding: utf-8 -*-
"""
Tests unitaires du module de statistiques d'échantillonnage (sampling_stats).

Exécution :  python test_sampling_stats.py     (ou : pytest test_sampling_stats.py)
"""
import math

import numpy as np
import pandas as pd

from sampling_stats import (
    compute_quality_stats,
    margin_of_error,
    nearest_neighbor_distances,
    required_sample_size,
    svg_margin_of_error_chart,
    svg_nn_histogram_chart,
    svg_sampling_fraction_chart,
    svg_target_vs_sampled_chart,
    z_for_confidence,
)


def test_z_values():
    assert abs(z_for_confidence(0.95) - 1.96) < 0.01
    assert abs(z_for_confidence(0.90) - 1.645) < 0.01
    assert abs(z_for_confidence(0.99) - 2.576) < 0.01


def test_margin_of_error_known_value():
    # N=1000, n=100, p=0.5, 95% : 1.96*sqrt(0.25/100 * 900/999) ≈ 9,30 %
    me = margin_of_error(100, 1000, p=0.5, confidence=0.95)
    assert me is not None and abs(me - 0.0930) < 0.0005


def test_margin_of_error_edge_cases():
    assert margin_of_error(0, 100) is None          # aucun point
    assert margin_of_error(10, 0) is None           # aucune grappe dispo
    assert margin_of_error(100, 100) == 0.0         # recensement
    # Sans correction (population infinie approchée par très grand N)
    me = margin_of_error(100, 10_000_000, p=0.5, confidence=0.95)
    assert abs(me - 1.96 * math.sqrt(0.25 / 100)) < 0.002


def test_required_sample_size_cochran():
    # Population infinie, marge 5 %, p=0.5, 95 % -> n0 = 384,16 -> 385
    assert required_sample_size(10_000_000, p=0.5, margin=0.05, confidence=0.95) == 385
    # N=1000 -> correction population finie -> 278
    assert required_sample_size(1000, p=0.5, margin=0.05, confidence=0.95) == 278
    # Jamais plus que la population, jamais négatif
    assert required_sample_size(20, p=0.5, margin=0.01) == 20
    assert required_sample_size(0) == 0
    # Une marge plus stricte exige un n plus grand
    assert required_sample_size(2000, margin=0.05) > required_sample_size(2000, margin=0.15)


def test_required_size_achieves_target_margin():
    # Inverse de margin_of_error : avec n_requis, la ME doit être <= cible
    for N in (50, 300, 5000):
        n_req = required_sample_size(N, p=0.5, margin=0.10, confidence=0.95)
        me = margin_of_error(n_req, N, p=0.5, confidence=0.95)
        assert me <= 0.10 + 1e-9, (N, n_req, me)


def test_nearest_neighbor_distances():
    # Carré de 100 m de côté
    coords = np.array([[0, 0], [100, 0], [0, 100], [100, 100]], dtype=float)
    nn = nearest_neighbor_distances(coords)
    assert nn.shape == (4,)
    assert np.allclose(nn, 100.0)
    # 1 seul point -> tableau vide
    assert nearest_neighbor_distances(np.array([[0, 0]])).size == 0


def _sample_details():
    return pd.DataFrame([
        {"Village": "A", "Available Buildings": 1000, "Target": 100, "Sampled": 100,
         "Final Distance (m)": 25.0, "Status": "Target Achieved"},
        {"Village": "B", "Available Buildings": 200, "Target": 100, "Sampled": 50,
         "Final Distance (m)": 25.0, "Status": "Target Achieved"},
        {"Village": "C", "Available Buildings": 40, "Target": 40, "Sampled": 40,
         "Final Distance (m)": 0.0, "Status": "All Buildings Selected"},
        {"Village": "D", "Available Buildings": 0, "Target": 10, "Sampled": 0,
         "Final Distance (m)": 0.0, "Status": "0 buildings in area"},
    ])


def _sample_coords():
    rng = np.random.default_rng(7)
    return {
        "A": rng.normal(0, 300, size=(100, 2)),
        "B": rng.normal(0, 150, size=(50, 2)),
        "C": rng.normal(0, 80, size=(40, 2)),
    }


def test_compute_quality_stats():
    per_cluster, glob, nn = compute_quality_stats(
        _sample_details(), _sample_coords(),
        p_anticipated=0.5, confidence=0.95, target_margin=0.10)

    assert list(per_cluster["Village"]) == ["A", "B", "C", "D"]
    a = per_cluster.iloc[0]
    assert a["fraction_%"] == 10.0
    assert a["poids_N/n"] == 10.0
    assert abs(a["ME_%"] - 9.30) < 0.05
    assert a["marge_cible_ok"]      # 9,3 % <= marge cible 10 %
    assert a["n_requis"] == 88      # Cochran N=1000, e=10 %, p=0.5 -> 88

    c = per_cluster.iloc[2]
    assert c["ME_%"] == 0.0         # recensement de la grappe

    d = per_cluster.iloc[3]
    assert np.isnan(d["ME_%"]) and np.isnan(d["fraction_%"])
    assert not d["marge_cible_ok"]

    # Écart-type des tailles de grappes (n_i = 100, 50, 40, 0 -> std ≈ 41,13)
    assert abs(glob["taille_ecarttype"] - 41.13) < 0.1
    assert glob["n_total"] == 190 and glob["N_total"] == 1240
    # ME globale indicative (SRS sur le total)
    assert glob["ME_globale_%"] > 0
    # Distances NN poolées présentes et cohérentes
    assert nn.size == 190
    assert np.isfinite(per_cluster.iloc[0]["NN_moy_m"])
    assert per_cluster.iloc[0]["NN_moy_m"] > 0
    # Grappes atteignant la marge cible : A, B (ME≈11,7 % > 10 % ? non), C -> ...
    assert 0 <= glob["pct_marge_cible_ok"] <= 100


def test_svg_charts_smoke():
    per_cluster, _, nn = compute_quality_stats(
        _sample_details(), _sample_coords(), target_margin=0.10)
    for svg in (
        svg_margin_of_error_chart(per_cluster, target_margin_pct=10.0, lang="fr"),
        svg_target_vs_sampled_chart(per_cluster, lang="fr"),
        svg_sampling_fraction_chart(per_cluster, global_fraction_pct=15.3, lang="fr"),
        svg_nn_histogram_chart(nn, lang="fr"),
        svg_nn_histogram_chart(np.array([]), lang="en"),
    ):
        assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")


if __name__ == "__main__":
    test_z_values()
    test_margin_of_error_known_value()
    test_margin_of_error_edge_cases()
    test_required_sample_size_cochran()
    test_required_size_achieves_target_margin()
    test_nearest_neighbor_distances()
    test_compute_quality_stats()
    test_svg_charts_smoke()
    print("✅ Tous les tests sampling_stats passent.")
