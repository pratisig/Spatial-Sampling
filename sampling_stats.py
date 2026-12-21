# -*- coding: utf-8 -*-
"""
Statistiques de qualité d'échantillonnage / Sampling quality statistics.

Module pur (numpy/pandas + bibliothèque standard uniquement) : aucun import
Streamlit/GeoPandas, afin de pouvoir être testé unitairement (voir
``test_sampling_stats.py``) et réutilisé dans ``app.py``.

Contexte méthodologique important
----------------------------------
Cet outil tire un échantillon de *bâtiments/ménages* ; il ne contient pas,
au moment du tirage, de variable d'enquête mesurée (couverture vaccinale,
prévalence, etc.). On ne peut donc pas calculer l'erreur standard *observée*
d'un indicateur qui n'existe pas encore.

En revanche, on peut — et c'est ce que fait ce module — calculer :

* la **marge d'erreur attendue** (demi-largeur de l'intervalle de confiance)
  pour l'estimation d'une proportion, pour une proportion anticipée ``p``
  (par défaut 0,5 = cas le plus défavorable, qui maximise la variance) et
  un niveau de confiance donné, avec **correction pour population finie**
  (CPF) tenant compte de la fraction sondée ``n/N`` de chaque grappe ;
* la **taille d'échantillon requise** (formule de Cochran avec CPF) pour
  atteindre une marge cible — c'est elle qui permet de dimensionner
  l'échantillon *avant* le tirage, grappe par grappe ;
* l'**écart-type** et le **coefficient de variation** des tailles de
  grappes (``n_i``), des fractions de sondage et des poids (``N_i/n_i``) :
  ils mesurent l'hétérogénéité du plan entre grappes ;
* la distribution des **distances au plus proche voisin** entre points
  échantillonnés d'une même grappe (moyenne, écart-type, minimum) :
  mesure concrète de la couverture spatiale obtenue.

Après la collecte, l'erreur standard d'une proportion *observée* se
recalculera avec la ``p`` réellement mesurée (et, pour un plan en grappes,
avec un effet de plan / DEFF tenant compte de la corrélation intra-grappe).
"""

from __future__ import annotations

import math
import statistics
import xml.sax.saxutils as sax

import numpy as np
import pandas as pd

__all__ = [
    "z_for_confidence",
    "margin_of_error",
    "required_sample_size",
    "nearest_neighbor_distances",
    "compute_quality_stats",
    "svg_margin_of_error_chart",
    "svg_target_vs_sampled_chart",
    "svg_sampling_fraction_chart",
    "svg_nn_histogram_chart",
]


# ---------------------------------------------------------------------------
# Formules de base (proportion, population finie)
# ---------------------------------------------------------------------------

def z_for_confidence(confidence: float = 0.95) -> float:
    """Quantile bilatéral de la loi normale pour un niveau de confiance.

    ``confidence`` est une fraction (0.90, 0.95, 0.99...).
    """
    confidence = float(confidence)
    if not 0.0 < confidence < 1.0:
        raise ValueError("confidence doit être compris entre 0 et 1 (ex : 0.95).")
    return statistics.NormalDist().inv_cdf((1.0 + confidence) / 2.0)


def margin_of_error(n, N, p: float = 0.5, confidence: float = 0.95):
    """Marge d'erreur (demi-largeur IC) pour estimer une proportion.

    e = z * sqrt( p(1-p)/n * (N-n)/(N-1) )

    Le terme (N-n)/(N-1) est la correction pour population finie : quand
    l'échantillon couvre une fraction notable de la population, la marge
    diminue (elle vaut 0 pour un recensement n = N).

    Retourne une fraction (0..1), ou ``None`` si elle n'est pas définie
    (n = 0 ou N = 0).
    """
    n = int(n)
    N = int(N)
    if N <= 0 or n <= 0:
        return None
    if n >= N or N == 1:
        return 0.0
    p = min(max(float(p), 0.0), 1.0)
    z = z_for_confidence(confidence)
    variance = (p * (1.0 - p) / n) * ((N - n) / (N - 1))
    return float(z * math.sqrt(max(variance, 0.0)))


def required_sample_size(N, p: float = 0.5, margin: float = 0.10,
                         confidence: float = 0.95) -> int:
    """Taille requise par grappe pour une marge cible (Cochran + CPF).

    n0 = z² · p(1-p) / e²          (population infinie)
    n  = n0 / (1 + (n0 - 1)/N)     (correction population finie)

    Retourne 0 si N = 0, sinon un entier plafonné à N (et au moins 1).
    """
    N = int(N)
    if N <= 0:
        return 0
    if margin is None or float(margin) <= 0:
        raise ValueError("La marge cible doit être strictement positive.")
    p = min(max(float(p), 0.0), 1.0)
    if p in (0.0, 1.0):
        return 1
    z = z_for_confidence(confidence)
    n0 = (z ** 2) * p * (1.0 - p) / (float(margin) ** 2)
    n_req = n0 / (1.0 + (n0 - 1.0) / N)
    return int(min(N, max(1, math.ceil(n_req))))


# ---------------------------------------------------------------------------
# Distances au plus proche voisin (coordonnées projetées en mètres)
# ---------------------------------------------------------------------------

def nearest_neighbor_distances(coords, block: int = 256) -> np.ndarray:
    """Distance au plus proche voisin pour chaque point d'une grappe.

    ``coords`` : tableau (k, 2) de coordonnées métriques (UTM).
    Calcule par blocs de lignes pour rester sobre en mémoire même si la
    grappe contient plusieurs milliers de points.
    Retourne un tableau de longueur k (vide si k < 2).
    """
    coords = np.asarray(coords, dtype=float)
    if coords.ndim != 2 or coords.shape[0] < 2 or coords.shape[1] < 2:
        return np.array([], dtype=float)
    coords = coords[:, :2]
    k = coords.shape[0]
    result = np.empty(k, dtype=float)
    for start in range(0, k, block):
        end = min(k, start + block)
        chunk = coords[start:end]
        # Distances chunk × tous les points
        diff = chunk[:, None, :] - coords[None, :, :]
        dists = np.sqrt(np.einsum("ijk,ijk->ij", diff, diff))
        # Le plus proche voisin : exclure le point lui-même (distance 0)
        for i in range(end - start):
            dists[i, start + i] = np.inf
        result[start:end] = dists.min(axis=1)
    return result


def _describe(values, prefix=""):
    """Moyenne / écart-type (échantillon, ddof=1) / min / médiane / max."""
    arr = np.asarray(values, dtype=float)
    arr = arr[np.isfinite(arr)]
    out = {f"{prefix}mean": np.nan, f"{prefix}std": np.nan,
           f"{prefix}min": np.nan, f"{prefix}median": np.nan,
           f"{prefix}max": np.nan, f"{prefix}n": int(arr.size)}
    if arr.size == 0:
        return out
    out[f"{prefix}mean"] = float(arr.mean())
    out[f"{prefix}median"] = float(np.median(arr))
    out[f"{prefix}min"] = float(arr.min())
    out[f"{prefix}max"] = float(arr.max())
    if arr.size >= 2:
        out[f"{prefix}std"] = float(arr.std(ddof=1))
    return out


# ---------------------------------------------------------------------------
# Statistiques de qualité par grappe et globales
# ---------------------------------------------------------------------------

PER_CLUSTER_COLUMNS = [
    "Village",
    "N_dispo",
    "n_cible",
    "n_obtenu",
    "fraction_%",
    "poids_N/n",
    "ME_%",
    "n_requis",
    "marge_cible_ok",
    "NN_moy_m",
    "NN_ecarttype_m",
    "NN_min_m",
    "NN_med_m",
]


def compute_quality_stats(village_details, coords_by_village=None,
                          p_anticipated: float = 0.5, confidence: float = 0.95,
                          target_margin: float = 0.10):
    """Calcule les indicateurs de qualité de l'échantillon.

    Paramètres
    ----------
    village_details : DataFrame avec colonnes ``Village``,
        ``Available Buildings``, ``Target``, ``Sampled`` (format produit
        par ``app.py``).
    coords_by_village : dict {nom de grappe (str): tableau (k,2) UTM en m}
        des points échantillonnés — pour les distances au plus proche voisin.
    p_anticipated, confidence, target_margin : fractions (0..1).

    Retourne (df_par_grappe, dict_global, distances_NN_poolées).
    """
    coords_by_village = coords_by_village or {}
    # Normalisation des clés en str pour apparier avec la colonne Village
    coords_norm = {str(k): v for k, v in coords_by_village.items()}

    rows = []
    nn_pooled = []
    for _, row in village_details.iterrows():
        village = row["Village"]
        N = int(row["Available Buildings"])
        n_target = int(row["Target"])
        n_sampled = int(row["Sampled"])

        fraction = (100.0 * n_sampled / N) if N > 0 else np.nan
        weight = (N / n_sampled) if n_sampled > 0 else np.nan

        me = margin_of_error(n_sampled, N, p_anticipated, confidence)
        me_pct = (100.0 * me) if me is not None else np.nan
        n_req = required_sample_size(N, p_anticipated, target_margin, confidence)
        margin_ok = bool(me is not None and me <= target_margin)

        nn = nearest_neighbor_distances(coords_norm.get(str(village), []))
        if nn.size:
            nn_pooled.extend(nn.tolist())
            nn_mean = float(nn.mean())
            nn_std = float(nn.std(ddof=1)) if nn.size >= 2 else np.nan
            nn_min = float(nn.min())
            nn_med = float(np.median(nn))
        else:
            nn_mean = nn_std = nn_min = nn_med = np.nan

        rows.append({
            "Village": village,
            "N_dispo": N,
            "n_cible": n_target,
            "n_obtenu": n_sampled,
            "fraction_%": fraction,
            "poids_N/n": weight,
            "ME_%": me_pct,
            "n_requis": n_req,
            "marge_cible_ok": margin_ok,
            "NN_moy_m": nn_mean,
            "NN_ecarttype_m": nn_std,
            "NN_min_m": nn_min,
            "NN_med_m": nn_med,
        })

    per_cluster = pd.DataFrame(rows, columns=PER_CLUSTER_COLUMNS)

    # --- Indicateurs globaux -------------------------------------------------
    g = {}
    if not per_cluster.empty:
        N_tot = int(per_cluster["N_dispo"].sum())
        n_tot = int(per_cluster["n_obtenu"].sum())
        valid_n = per_cluster["N_dispo"] > 0

        g["n_clusters"] = int(len(per_cluster))
        g["N_total"] = N_tot
        g["n_total"] = n_tot
        g["fraction_globale_%"] = (100.0 * n_tot / N_tot) if N_tot > 0 else np.nan

        me_globale = margin_of_error(n_tot, N_tot, p_anticipated, confidence)
        g["ME_globale_%"] = (100.0 * me_globale) if me_globale is not None else np.nan
        g["n_requis_total"] = required_sample_size(
            N_tot, p_anticipated, target_margin, confidence)

        # Variabilité inter-grappes : tailles, fractions, poids (écart-type)
        for col, key in (("n_obtenu", "taille"),
                         ("fraction_%", "fraction"),
                         ("poids_N/n", "poids"),
                         ("ME_%", "ME")):
            vals = per_cluster.loc[valid_n, col].to_numpy(dtype=float) \
                if col != "n_obtenu" else per_cluster[col].to_numpy(dtype=float)
            desc = _describe(vals, prefix=f"{key}_")
            g.update({f"{key}_moy": desc[f"{key}_mean"],
                      f"{key}_ecarttype": desc[f"{key}_std"],
                      f"{key}_min": desc[f"{key}_min"],
                      f"{key}_max": desc[f"{key}_max"]})
            mean_v, std_v = desc[f"{key}_mean"], desc[f"{key}_std"]
            g[f"{key}_CV_%"] = (100.0 * std_v / mean_v) \
                if (np.isfinite(mean_v) and np.isfinite(std_v) and mean_v != 0) else np.nan

        # Taux d'atteinte des cibles et de la marge cible
        cibles = per_cluster["n_cible"] > 0
        if cibles.any():
            g["pct_cibles_atteintes"] = 100.0 * float(
                (per_cluster.loc[cibles, "n_obtenu"] >= per_cluster.loc[cibles, "n_cible"]).mean())
        else:
            g["pct_cibles_atteintes"] = np.nan
        me_ok_den = per_cluster.loc[valid_n, "ME_%"].notna()
        if me_ok_den.any():
            g["pct_marge_cible_ok"] = 100.0 * float(
                per_cluster.loc[valid_n, "marge_cible_ok"][me_ok_den].mean())
        else:
            g["pct_marge_cible_ok"] = np.nan

        # Distances au plus proche voisin poolées (toutes grappes)
        nn_desc = _describe(nn_pooled, prefix="NN_")
        g.update({
            "NN_moy_m": nn_desc["NN_mean"],
            "NN_ecarttype_m": nn_desc["NN_std"],
            "NN_min_m": nn_desc["NN_min"],
            "NN_med_m": nn_desc["NN_median"],
            "NN_max_m": nn_desc["NN_max"],
        })
        # Yamag : écart-type moyen des NN intra-grappe
        g["NN_ecarttype_moyen_grappes_m"] = float(
            per_cluster["NN_ecarttype_m"].mean()) \
            if per_cluster["NN_ecarttype_m"].notna().any() else np.nan
    else:
        g.update({"n_clusters": 0, "N_total": 0, "n_total": 0})

    return per_cluster, g, np.asarray(nn_pooled, dtype=float)


# ---------------------------------------------------------------------------
# Graphiques SVG (autonomes, sans dépendance — affichables via st.markdown
# et réutilisables tels quels dans le rapport HTML)
# ---------------------------------------------------------------------------

def _fmt(value, lang="fr", decimals=1):
    if value is None or (isinstance(value, float) and not np.isfinite(value)):
        return "—"
    txt = f"{float(value):.{decimals}f}"
    return txt.replace(".", ",") if lang == "fr" else txt


def _nice_max(value, steps=(1, 2, 2.5, 5, 10)):
    if value is None or not np.isfinite(value) or value <= 0:
        return 1.0
    raw = float(value) * 1.12
    magnitude = 10 ** math.floor(math.log10(raw))
    normalized = raw / magnitude
    for step in steps:
        if normalized <= step:
            return step * magnitude
    return 10 * magnitude


def _esc(text):
    return sax.escape(str(text), {'"': "&quot;"})


def _svg_open(width, height, title):
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" '
        f'style="max-width:100%;height:auto;font-family:sans-serif;" '
        f'xmlns="http://www.w3.org/2000/svg"><title>{_esc(title)}</title>'
    )


def svg_margin_of_error_chart(per_cluster, target_margin_pct, confidence_pct=95,
                              lang="fr"):
    """Barres horizontales : marge d'erreur attendue par grappe.

    Ligne verticale pointillée rouge = marge cible. Barre rouge si la
    grappe dépasse la cible (précision insuffisante), verte sinon.
    """
    labels = {
        "fr": (f"Marge d'erreur attendue par grappe (IC {confidence_pct:.0f}%, p anticipée)",
               "Marge cible", "n/a (aucun ménage)"),
        "en": (f"Expected margin of error by cluster (CI {confidence_pct:.0f}%, anticipated p)",
               "Target margin", "n/a (no households)"),
    }
    title, target_lbl, na_lbl = labels.get(lang, labels["fr"])

    df = per_cluster.copy()
    # Tri décroissant de la ME (les indéfinies en dernier)
    df["_me_sort"] = df["ME_%"].fillna(-1)
    df = df.sort_values("_me_sort", ascending=False)

    left, right, top, bottom = 175, 70, 14, 48
    plot_w = 760 - left - right
    row_h, gap = 25, 7
    plot_h = max(60, len(df) * (row_h + gap))
    height = top + plot_h + bottom
    width = 760

    finite = df["ME_%"].dropna()
    xmax = _nice_max(max(finite.max() if len(finite) else 0, target_margin_pct))
    ticks = [xmax * i / 5 for i in range(6)]

    parts = [_svg_open(width, height, title)]
    x0, y0 = left, top
    # Grille verticale + graduations
    for t in ticks:
        x = x0 + plot_w * t / xmax
        parts.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y0+plot_h}" stroke="#e5e8e8" stroke-width="1"/>')
        parts.append(f'<text x="{x:.1f}" y="{y0+plot_h+18}" font-size="11" fill="#7f8c8d" text-anchor="middle">{_fmt(t, lang, 1)}%</text>')
    # Axe
    parts.append(f'<line x1="{x0}" y1="{y0+plot_h}" x2="{x0+plot_w}" y2="{y0+plot_h}" stroke="#95a5a6"/>')

    for i, (_, row) in enumerate(df.iterrows()):
        y = y0 + i * (row_h + gap)
        name = str(row["Village"])
        if len(name) > 24:
            name = name[:23] + "…"
        parts.append(f'<text x="{x0-8}" y="{y+row_h/2+4:.1f}" font-size="12" fill="#2c3e50" text-anchor="end">{_esc(name)}</text>')
        me = row["ME_%"]
        if pd.isna(me):
            parts.append(f'<text x="{x0+6}" y="{y+row_h/2+4:.1f}" font-size="11" fill="#95a5a6">{na_lbl}</text>')
            continue
        w = plot_w * float(me) / xmax
        color = "#c0392b" if float(me) > float(target_margin_pct) else "#16a085"
        parts.append(f'<rect x="{x0}" y="{y}" width="{max(w,1.5):.1f}" height="{row_h}" rx="3" fill="{color}"/>')
        parts.append(f'<text x="{x0+w+6:.1f}" y="{y+row_h/2+4:.1f}" font-size="11" fill="#2c3e50">{_fmt(me, lang, 1)}%</text>')

    # Ligne de la marge cible
    if xmax > 0 and float(target_margin_pct) <= xmax:
        tx = x0 + plot_w * float(target_margin_pct) / xmax
        parts.append(f'<line x1="{tx:.1f}" y1="{y0}" x2="{tx:.1f}" y2="{y0+plot_h}" stroke="#c0392b" stroke-width="2" stroke-dasharray="6,4"/>')
        parts.append(f'<text x="{tx:.1f}" y="{y0+plot_h+34}" font-size="11" font-weight="bold" fill="#c0392b" text-anchor="middle">{_esc(target_lbl)} {_fmt(target_margin_pct, lang, 1)}%</text>')
    parts.append("</svg>")
    return "".join(parts)


def svg_target_vs_sampled_chart(per_cluster, lang="fr"):
    """Barres groupées verticales : n cible vs n obtenu par grappe."""
    labels = {
        "fr": ("Taille d'échantillon : cible vs obtenu par grappe", "Cible", "Obtenu"),
        "en": ("Sample size: target vs achieved by cluster", "Target", "Achieved"),
    }
    title, target_lbl, achieved_lbl = labels.get(lang, labels["fr"])
    df = per_cluster.reset_index(drop=True)
    ncat = max(len(df), 1)

    width, height = 760, 330
    left, right, top, bottom = 52, 14, 34, 78
    plot_w, plot_h = width - left - right, height - top - bottom
    ymax = _nice_max(max(float(df["n_cible"].max()) if len(df) else 0,
                         float(df["n_obtenu"].max()) if len(df) else 0))
    ticks = [ymax * i / 5 for i in range(6)]

    parts = [_svg_open(width, height, title)]
    # Légende
    parts.append(f'<rect x="{left}" y="8" width="14" height="14" fill="#95a5a6"/><text x="{left+20}" y="20" font-size="12" fill="#2c3e50">{_esc(target_lbl)}</text>')
    parts.append(f'<rect x="{left+95}" y="8" width="14" height="14" fill="#2980b9"/><text x="{left+115}" y="20" font-size="12" fill="#2c3e50">{_esc(achieved_lbl)}</text>')

    y0 = top
    for t in ticks:
        y = y0 + plot_h - plot_h * t / ymax
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#e5e8e8"/>')
        parts.append(f'<text x="{left-8}" y="{y+4:.1f}" font-size="11" fill="#7f8c8d" text-anchor="end">{_fmt(t, lang, 0)}</text>')

    slot = plot_w / ncat
    bar_w = max(4.0, min(26.0, slot * 0.34))
    for i, (_, row) in enumerate(df.iterrows()):
        cx = left + slot * i + slot / 2
        for j, (col, color) in enumerate((("n_cible", "#95a5a6"), ("n_obtenu", "#2980b9"))):
            v = float(row[col])
            h = plot_h * v / ymax if ymax else 0
            x = cx - bar_w - 1.5 if j == 0 else cx + 1.5
            y = y0 + plot_h - h
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(h,0):.1f}" rx="2" fill="{color}"/>')
            if v > 0:
                parts.append(f'<text x="{x+bar_w/2:.1f}" y="{y-4:.1f}" font-size="10" fill="#2c3e50" text-anchor="middle">{_fmt(v, lang, 0)}</text>')
        name = str(row["Village"])
        if len(name) > 14:
            name = name[:13] + "…"
        label_y = y0 + plot_h + 14
        parts.append(
            f'<text x="{cx:.1f}" y="{label_y}" font-size="11" fill="#2c3e50" '
            f'text-anchor="end" transform="rotate(-35 {cx:.1f} {label_y})">{_esc(name)}</text>'
        )
    parts.append(f'<line x1="{left}" y1="{y0+plot_h}" x2="{left+plot_w}" y2="{y0+plot_h}" stroke="#95a5a6"/>')
    parts.append("</svg>")
    return "".join(parts)


def svg_sampling_fraction_chart(per_cluster, global_fraction_pct, lang="fr"):
    """Barres verticales : fraction d'échantillonnage n/N (%) par grappe."""
    labels = {
        "fr": ("Fraction d'échantillonnage (n/N) par grappe", "Fraction globale"),
        "en": ("Sampling fraction (n/N) by cluster", "Overall fraction"),
    }
    title, global_lbl = labels.get(lang, labels["fr"])
    df = per_cluster.reset_index(drop=True)
    ncat = max(len(df), 1)

    width, height = 760, 330
    left, right, top, bottom = 52, 14, 18, 78
    plot_w, plot_h = width - left - right, height - top - bottom
    finite = df["fraction_%"].dropna()
    ymax = _nice_max(max(float(finite.max()) if len(finite) else 0, 10))
    ticks = [ymax * i / 5 for i in range(6)]

    parts = [_svg_open(width, height, title)]
    y0 = top
    for t in ticks:
        y = y0 + plot_h - plot_h * t / ymax
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#e5e8e8"/>')
        parts.append(f'<text x="{left-8}" y="{y+4:.1f}" font-size="11" fill="#7f8c8d" text-anchor="end">{_fmt(t, lang, 0)}%</text>')

    slot = plot_w / ncat
    bar_w = max(4.0, min(34.0, slot * 0.62))
    for i, (_, row) in enumerate(df.iterrows()):
        cx = left + slot * i + slot / 2
        v = row["fraction_%"]
        x = cx - bar_w / 2
        if pd.notna(v):
            h = plot_h * float(v) / ymax if ymax else 0
            y = y0 + plot_h - h
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{max(h,0):.1f}" rx="2" fill="#16a085"/>')
            parts.append(f'<text x="{cx:.1f}" y="{y-4:.1f}" font-size="10" fill="#2c3e50" text-anchor="middle">{_fmt(v, lang, 1)}%</text>')
        name = str(row["Village"])
        if len(name) > 14:
            name = name[:13] + "…"
        label_y = y0 + plot_h + 14
        parts.append(
            f'<text x="{cx:.1f}" y="{label_y}" font-size="11" fill="#2c3e50" '
            f'text-anchor="end" transform="rotate(-35 {cx:.1f} {label_y})">{_esc(name)}</text>'
        )

    if global_fraction_pct is not None and np.isfinite(global_fraction_pct) \
            and 0 <= float(global_fraction_pct) <= ymax:
        y = y0 + plot_h - plot_h * float(global_fraction_pct) / ymax
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#d35400" stroke-width="2" stroke-dasharray="6,4"/>')
        parts.append(f'<text x="{left+plot_w-4}" y="{y-5:.1f}" font-size="11" font-weight="bold" fill="#d35400" text-anchor="end">{_esc(global_lbl)} : {_fmt(global_fraction_pct, lang, 1)}%</text>')

    parts.append(f'<line x1="{left}" y1="{y0+plot_h}" x2="{left+plot_w}" y2="{y0+plot_h}" stroke="#95a5a6"/>')
    parts.append("</svg>")
    return "".join(parts)


def svg_nn_histogram_chart(nn_values, lang="fr"):
    """Histogramme des distances au plus proche voisin (points échantillonnés).

    Affiche aussi la moyenne et l'écart-type (moyenne ± 1 écart-type) :
    plus la distribution est resserrée, plus la couverture spatiale est
    régulière.
    """
    labels = {
        "fr": ("Distribution des distances au plus proche voisin (m)",
               "Moyenne", "Moyenne ± écart-type", "Pas assez de points (≥ 2 par grappe requis)"),
        "en": ("Distribution of nearest-neighbour distances (m)",
               "Mean", "Mean ± 1 std. dev.", "Not enough points (≥ 2 per cluster required)"),
    }
    title, mean_lbl, pm_lbl, empty_lbl = labels.get(lang, labels["fr"])
    values = np.asarray(nn_values, dtype=float)
    values = values[np.isfinite(values)]

    width, height = 760, 330
    left, right, top, bottom = 52, 14, 36, 52
    plot_w, plot_h = width - left - right, height - top - bottom
    y0 = top

    parts = [_svg_open(width, height, title)]
    if values.size < 2:
        parts.append(f'<text x="{width/2}" y="{height/2}" font-size="14" fill="#7f8c8d" text-anchor="middle">{_esc(empty_lbl)}</text>')
        parts.append("</svg>")
        return "".join(parts)

    nbins = int(min(20, max(5, round(math.sqrt(values.size)))))
    counts, edges = np.histogram(values, bins=nbins)
    xmax = _nice_max(edges[-1])
    ymax = _nice_max(float(counts.max()) if counts.size else 1)
    ticks_x = [xmax * i / 5 for i in range(6)]
    ticks_y = [ymax * i / 5 for i in range(6)]

    for t in ticks_y:
        y = y0 + plot_h - plot_h * t / ymax
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left+plot_w}" y2="{y:.1f}" stroke="#e5e8e8"/>')
        parts.append(f'<text x="{left-8}" y="{y+4:.1f}" font-size="11" fill="#7f8c8d" text-anchor="end">{_fmt(t, lang, 0)}</text>')
    for t in ticks_x:
        x = left + plot_w * t / xmax
        parts.append(f'<text x="{x:.1f}" y="{y0+plot_h+18}" font-size="11" fill="#7f8c8d" text-anchor="middle">{_fmt(t, lang, 0)}</text>')

    bin_w_px = plot_w * float(edges[1] - edges[0]) / xmax if nbins else plot_w
    for count, edge in zip(counts, edges[:-1]):
        if count == 0:
            continue
        x = left + plot_w * float(edge) / xmax
        h = plot_h * float(count) / ymax
        y = y0 + plot_h - h
        parts.append(f'<rect x="{x+0.5:.1f}" y="{y:.1f}" width="{max(bin_w_px-1,1):.1f}" height="{h:.1f}" fill="#2980b9" opacity="0.85"/>')

    mean_v = float(values.mean())
    std_v = float(values.std(ddof=1)) if values.size >= 2 else 0.0
    for value, color, dash, txt in (
        (mean_v, "#1a5276", "", f"{mean_lbl} : {_fmt(mean_v, lang, 1)} m"),
        (mean_v - std_v, "#e67e22", ' stroke-dasharray="5,4"', ""),
        (mean_v + std_v, "#e67e22", ' stroke-dasharray="5,4"', f"{pm_lbl} : ±{_fmt(std_v, lang, 1)} m"),
    ):
        if 0 <= value <= xmax:
            x = left + plot_w * value / xmax
            tx = min(max(x, left + 4), left + plot_w - 4)
            anchor = "middle"
            parts.append(f'<line x1="{x:.1f}" y1="{y0}" x2="{x:.1f}" y2="{y0+plot_h}" stroke="{color}" stroke-width="2"{dash}/>')
            if txt:
                parts.append(f'<text x="{tx:.1f}" y="{y0-8}" font-size="11" font-weight="bold" fill="{color}" text-anchor="{anchor}">{_esc(txt)}</text>')

    parts.append(f'<line x1="{left}" y1="{y0+plot_h}" x2="{left+plot_w}" y2="{y0+plot_h}" stroke="#95a5a6"/>')
    parts.append("</svg>")
    return "".join(parts)
