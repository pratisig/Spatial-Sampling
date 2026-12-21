# -*- coding: utf-8 -*-
"""
Constrained Random Spatial Sampling Tool
Designed for Epidemiologists and Field Teams (Vaccination & Health Surveys)
Author: Arena.ai Agent
Date: 2026-07-28
"""

import os
import sys
import io
import zipfile
import tempfile
import datetime
import numpy as np
import pandas as pd
import geopandas as gpd
import shapely
from shapely.geometry import Point, MultiPoint, Polygon
from shapely.ops import voronoi_diagram
import gpxpy
import gpxpy.gpx
import streamlit as st
import folium
from streamlit_folium import st_folium
from folium.plugins import MarkerCluster

# Rendu des cartes 100% hors-ligne (Leaflet + plugins embarqués, sans CDN).
import offline_folium
offline_folium.patch_folium_offline()

# Statistiques de qualité d'échantillonnage (marge d'erreur, taille requise,
# écart-types inter-grappes, distances au plus proche voisin) — module pur
# sans dépendance Streamlit/GeoPandas, testé par test_sampling_stats.py.
import sampling_stats as sstats

# Set Page Config
st.set_page_config(
    page_title="🌍 Échantillonnage Spatial des Ménages / Spatial Sampling",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Translations Dictionary
TRANSLATIONS = {
    'fr': {
        'title': "🌍 Échantillonnage Spatial des Ménages",
        'subtitle': "Outil d'échantillonnage aléatoire spatial contraint pour les enquêtes épidémiologiques et de vaccination",
        'lang_selector': "Langue / Language",
        'mode_selector': "Source des données",
        'real_data': "Importer mes propres données (Shapefile, GeoJSON, GPKG, CSV, Excel)",
        'sim_data': "Générer des données de simulation (Dakar, Sénégal)",
        'load_bld': "Couche des Bâtiments / Ménages",
        'load_bld_help': "Fichier de points représentant tous les bâtiments éligibles de la zone.",
        'load_vil': "Couche des Villages / Localités",
        'load_vil_help': "Fichier de points (centroids des villages) ou polygones (limites officielles).",
        'bld_lat_col': "Colonne Latitude (Bâtiments)",
        'bld_lon_col': "Colonne Longitude (Bâtiments)",
        'vil_lat_col': "Colonne Latitude (Villages)",
        'vil_lon_col': "Colonne Longitude (Villages)",
        'vil_name_field': "Champ du nom du village / de la localité",
        'params_header': "⚙️ Paramètres d'Échantillonnage",
        'radius_lbl': "Rayon de recherche (mètres) - si villages sous forme de points",
        'radius_help': "Rayon du tampon autour des points de village pour délimiter les zones d'influence.",
        'dist_lbl': "Distance minimale entre ménages sélectionnés (mètres)",
        'dist_help': "Évite la concentration spatiale des ménages (effet de grappe trop prononcé).",
        'method_lbl': "Méthode de calcul du nombre de ménages",
        'fixed_method': "Nombre fixe de ménages par village",
        'percent_method': "Pourcentage de bâtiments par village",
        'total_method': "Allocation d'un échantillon total (proportionnel au nombre de bâtiments)",
        'custom_method': "Personnalisé : taille propre à chaque grappe / village",
        'sample_val_lbl': "Valeur de l'échantillon",
        'sample_val_help': "Nombre de ménages à sélectionner, pourcentage, ou taille globale de l'échantillon.",
        'stats_subheader': "📐 Précision statistique visée (dimensionnement)",
        'p_anticipated_lbl': "Proportion anticipée p (%) — 50 % = cas le plus défavorable",
        'p_anticipated_help': "Proportion que vous prévoyez d'observer (ex : couverture vaccinale attendue). 50 % maximise la variance et donc la marge d'erreur : c'est le choix prudent par défaut.",
        'confidence_lbl': "Niveau de confiance",
        'margin_target_lbl': "Marge d'erreur cible (%)",
        'margin_target_help': "Précision souhaitée pour l'estimation d'une proportion. Sert à calculer la taille d'échantillon requise par grappe (formule de Cochran, correction pour population finie).",
        'custom_default_lbl': "Taille par défaut proposée pour chaque grappe",
        'custom_table_help': "Tableau personnalisé par grappe : modifiez la colonne « n_personnalisé » (0 = grappe exclue). « N_dispo » = bâtiments détectés dans la grappe ; « n_requis » = taille nécessaire pour atteindre la marge cible ci-dessus.",
        'quality_hdr': "📈 Qualité statistique de l'échantillon",
        'quality_note_title': "🧮 Comment lire ces indicateurs ?",
        'metric_me_global': "Marge d'erreur globale*",
        'metric_std_sizes': "Écart-type des tailles de grappes",
        'metric_fraction': "Fraction globale échantillonnée",
        'metric_nn': "Écart-type des distances entre points",
        'metric_precision_ok': "Grappes dans la marge cible",
        'relax_lbl': "Relâcher la contrainte de distance si nécessaire",
        'relax_help': "Si activé, l'algorithme réduira progressivement la distance minimale si le nombre cible de ménages ne peut pas être atteint dans un village.",
        'run_btn': "🚀 Lancer l'Échantillonnage Spatial",
        'out_path_lbl': "Dossier de sauvegarde local (sur votre ordinateur)",
        'export_gpx_lbl': "Exporter les fichiers GPX par village (pour OsmAnd)",
        'export_kml_lbl': "Exporter les fichiers KML par village (pour Google Earth)",
        'export_report_lbl': "Générer le rapport de synthèse HTML/PDF",
        'summary_hdr': "📊 Rapport de Synthèse",
        'metric_villages': "Villages traités",
        'metric_buildings': "Bâtiments totaux",
        'metric_sampled': "Ménages échantillonnés",
        'metric_success': "Taux de réussite",
        'metric_avg_dist': "Distance moyenne réelle",
        'map_title': "🗺️ Carte Interactive des Échantillons",
        'map_help': "Utilisez le menu en haut à droite de la carte pour changer le fond de carte (OSM ou Image Sat) ou afficher/masquer les couches.",
        'download_hdr': "📥 Téléchargement des Résultats",
        'download_btn': "Télécharger le pack complet de résultats (ZIP)",
        'save_success': "✅ Fichiers sauvegardés localement avec succès dans le dossier :",
        'no_bld_in_vil': "⚠️ Le village '{vil}' n'a aucun bâtiment dans son aire d'influence.",
        'sampling_details': "Détails d'échantillonnage par village",
        'table_vil': "Village",
        'table_bld': "Bâtiments dispo",
        'table_target': "Cible",
        'table_sampled': "Échantillon",
        'table_dist': "Distance finale",
        'table_status': "Statut",
        'osmand_guide': "📱 Guide d'intégration OsmAnd (Navigation Offline)",
        'osmand_steps': """
1. **Copier les fichiers GPX** : Transférez les fichiers GPX du dossier `gpx_exports` vers votre téléphone Android/iOS (via câble USB, email, WhatsApp, ou Google Drive).
2. **Importer dans OsmAnd** :
   - Ouvrez OsmAnd.
   - Allez dans le menu principal ☰ ➔ **Mes lieux** (My Places) ➔ **Traces** (Tracks).
   - Cliquez sur le bouton d'import **+** en bas, et sélectionnez le ou les fichiers GPX.
3. **Naviguer sur le terrain** :
   - Les ménages sélectionnés apparaîtront sous forme d'étoiles ou de points de couleur sur votre carte offline.
   - En cliquant sur un point, vous verrez son identifiant unique (ex: `Yoff_05`) et sa description.
   - Utilisez le guidage GPS piéton ou voiture de OsmAnd pour vous rendre exactement sur le toit du bâtiment sélectionné.
""",
        'google_earth_guide': "💻 Guide d'intégration Google Earth (KML)",
        'google_earth_steps': """
1. **Ouvrir dans Google Earth** : Double-cliquez sur n'importe quel fichier KML du dossier `kml_exports` pour l'ouvrir dans Google Earth Pro (sur PC) ou l'application mobile Google Earth.
2. **Visualiser en 3D** : Observez la position exacte des ménages sélectionnés directement sur l'imagerie satellite haute résolution en 3D pour valider la faisabilité du terrain avant le départ des équipes de vaccination.
""",
        'intro_desc': """
Cet outil réalise un **échantillonnage spatial aléatoire contraint** de ménages (bâtiments) au sein des zones de responsabilité (catchments) de chaque village.
Il est conçu spécifiquement pour les enquêtes de couverture vaccinale, les études épidémiologiques et la planification des équipes humanitaires sur le terrain.

**Améliorations majeures incluses :**
* 🧩 **Détourage automatique par polygone de Voronoi (Thiessen) et Tampon** si vous ne disposez que des coordonnées ponctuelles des villages. Cela garantit des zones de responsabilité non chevauchantes et géographiquement cohérentes.
* 📏 **Contrainte de distance minimale adaptative** : Évite les biais de regroupement spatial (clusters) en maintenant les ménages espacés. Si un village est trop petit ou dense, l'outil réduit intelligemment la contrainte pour atteindre la taille cible tout en maintenant le maximum d'espacement possible !
* 🎒 **Export direct OsmAnd (GPX) et Google Earth (KML)** : Permet de guider les équipes directement sur les toits ciblés sans réseau mobile.
""",
        'sel_village_warning': "Veuillez sélectionner le champ contenant le nom des villages dans la barre latérale."
    },
    'en': {
        'title': "🌍 Household Spatial Sampling Tool",
        'subtitle': "Constrained random spatial sampling tool for epidemiological surveys and vaccination campaigns",
        'lang_selector': "Language / Langue",
        'mode_selector': "Data Source",
        'real_data': "Upload my own data (Shapefile, GeoJSON, GPKG, CSV, Excel)",
        'sim_data': "Generate simulated data (Dakar, Senegal)",
        'load_bld': "Buildings / Households Layer",
        'load_bld_help': "Point file representing all eligible buildings in the zone.",
        'load_vil': "Villages / Localities Layer",
        'load_vil_help': "Point file (village centroids) or polygon file (official boundaries).",
        'bld_lat_col': "Latitude Column (Buildings)",
        'bld_lon_col': "Longitude Column (Buildings)",
        'vil_lat_col': "Latitude Column (Villages)",
        'vil_lon_col': "Longitude Column (Villages)",
        'vil_name_field': "Village / Locality Name Field",
        'params_header': "⚙️ Sampling Parameters",
        'radius_lbl': "Search Radius (meters) - if villages are points",
        'radius_help': "Buffer distance around village points to delineate catchment areas.",
        'dist_lbl': "Minimum distance between selected households (meters)",
        'dist_help': "Avoids spatial clustering of selected households (prevents cluster effect).",
        'method_lbl': "Sample Size Allocation Method",
        'fixed_method': "Fixed number of households per village",
        'percent_method': "Percentage of buildings in each village",
        'total_method': "Proportional allocation of a total sample size (based on building count)",
        'custom_method': "Custom: specific size for each cluster / village",
        'sample_val_lbl': "Sample Value",
        'sample_val_help': "Number of households to select, percentage, or overall target sample size.",
        'stats_subheader': "📐 Target statistical precision (sizing)",
        'p_anticipated_lbl': "Anticipated proportion p (%) — 50% = worst case",
        'p_anticipated_help': "Proportion you expect to observe (e.g. expected vaccination coverage). 50% maximizes variance and thus the margin of error: the safe default.",
        'confidence_lbl': "Confidence level",
        'margin_target_lbl': "Target margin of error (%)",
        'margin_target_help': "Desired precision for estimating a proportion. Used to compute the required sample size per cluster (Cochran's formula, finite population correction).",
        'custom_default_lbl': "Default size proposed for each cluster",
        'custom_table_help': "Per-cluster custom table: edit the “n_custom” column (0 = cluster excluded). “N_avail” = buildings found in the cluster; “n_required” = size needed to meet the target margin above.",
        'quality_hdr': "📈 Statistical quality of the sample",
        'quality_note_title': "🧮 How to read these indicators?",
        'metric_me_global': "Overall margin of error*",
        'metric_std_sizes': "Std. dev. of cluster sizes",
        'metric_fraction': "Overall sampling fraction",
        'metric_nn': "Std. dev. of distances between points",
        'metric_precision_ok': "Clusters within target margin",
        'relax_lbl': "Relax distance constraint if necessary",
        'relax_help': "If enabled, the algorithm will progressively reduce the minimum distance if the target sample size cannot be met in a village.",
        'run_btn': "🚀 Run Spatial Sampling",
        'out_path_lbl': "Local save folder (on your computer)",
        'export_gpx_lbl': "Export GPX files by village (for OsmAnd)",
        'export_kml_lbl': "Export KML files by village (for Google Earth)",
        'export_report_lbl': "Generate summary HTML/PDF report",
        'summary_hdr': "📊 Sampling Report Summary",
        'metric_villages': "Villages processed",
        'metric_buildings': "Total buildings",
        'metric_sampled': "Sampled households",
        'metric_success': "Success rate",
        'metric_avg_dist': "Actual average distance",
        'map_title': "🗺️ Interactive Sample Map",
        'map_help': "Use the layer control menu in the upper-right corner of the map to switch to Satellite imagery or toggle layers.",
        'download_hdr': "📥 Download Results",
        'download_btn': "Download Complete Results Pack (ZIP)",
        'save_success': "✅ Files successfully saved locally in the folder:",
        'no_bld_in_vil': "⚠️ Village '{vil}' has 0 buildings in its catchment area.",
        'sampling_details': "Sampling details by village",
        'table_vil': "Village",
        'table_bld': "Available buildings",
        'table_target': "Target",
        'table_sampled': "Sampled",
        'table_dist': "Final distance",
        'table_status': "Status",
        'osmand_guide': "📱 OsmAnd Integration Guide (Offline Navigation)",
        'osmand_steps': """
1. **Copy GPX Files**: Transfer the GPX files from the `gpx_exports` folder to your Android/iOS phone (via USB, email, WhatsApp, or Google Drive).
2. **Import into OsmAnd**:
   - Open OsmAnd.
   - Go to main menu ☰ ➔ **My Places** ➔ **Tracks**.
   - Click the **+** (Import) button at the bottom and choose your GPX file(s).
3. **Field Navigation**:
   - The selected households will appear as star icons or colored markers on your offline map.
   - Tap on any point to see its unique identifier (e.g. `Yoff_05`) and details.
   - Use OsmAnd's offline navigation (car or walking mode) to guide you directly to the roof of the selected household!
""",
        'google_earth_guide': "💻 Google Earth & KML Integration Guide",
        'google_earth_steps': """
1. **Open in Google Earth**: Double-click any KML file in the `kml_exports` folder to open it in Google Earth Pro (desktop) or the Google Earth mobile app.
2. **3D Visualization**: Inspect the precise location of the selected households on high-resolution 3D satellite imagery to evaluate terrain accessibility before deploying field teams.
""",
        'intro_desc': """
This tool performs **constrained random spatial sampling** of households (buildings) within village catchment zones.
It is specifically designed for vaccine coverage surveys, epidemiological studies, and field team planning in humanitarian and resource-limited settings.

**Key Features Included:**
* 🧩 **Automatic Catchment Delineation (Voronoi/Thiessen + Buffer)** if you only have point coordinates of villages. This guarantees non-overlapping, geographically continuous catchment zones.
* 📏 **Adaptive Minimum Distance Constraint**: Prevents spatial clustering of samples by keeping points spaced apart. If a village is too small or dense, the tool safely relaxes the constraint to meet the target sample size while maintaining optimal spatial spacing.
* 🎒 **OsmAnd (GPX) and Google Earth (KML) Export**: Allows direct navigation to targeted rooftops in the field without any cellular connection.
""",
        'sel_village_warning': "Please select the field containing village names in the sidebar."
    }
}

# --- HELPER FUNCTIONS ---

def get_utm_epsg(gdf):
    """
    Automatically detects the optimal UTM zone EPSG code for a GeoDataFrame based on its centroid.
    """
    centroid = gdf.geometry.union_all().centroid
    lon, lat = centroid.x, centroid.y
    utm_zone = int(np.floor((lon + 180) / 6) + 1)
    epsg = 32600 + utm_zone if lat >= 0 else 32700 + utm_zone
    return epsg

def detect_lat_lon_cols(columns):
    """
    Tries to auto-detect latitude and longitude columns in a pandas DataFrame.
    """
    lat_candidates = ['lat', 'latitude', 'y', 'lat_wgs84', 'latitude_dec', 'latitude_degrees', 'coord_y']
    lon_candidates = ['lon', 'longitude', 'x', 'lon_wgs84', 'longitude_dec', 'longitude_degrees', 'lng', 'coord_x']
    
    detected_lat = None
    detected_lon = None
    
    cols_lower = [c.lower() for c in columns]
    for cand in lat_candidates:
        if cand in cols_lower:
            detected_lat = columns[cols_lower.index(cand)]
            break
            
    for cand in lon_candidates:
        if cand in cols_lower:
            detected_lon = columns[cols_lower.index(cand)]
            break
            
    return detected_lat, detected_lon

def load_spatial_data(uploaded_file, file_name, is_village=False):
    """
    Loads spatial files (Shapefile, GeoJSON, GPKG, CSV, Excel) and returns a WGS84 GeoDataFrame.
    """
    if file_name.endswith('.zip'):
        # Save zip to temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp:
            tmp.write(uploaded_file.read())
            tmp_path = tmp.name
        try:
            gdf = gpd.read_file(tmp_path, engine="pyogrio")
            if gdf.crs is None:
                gdf.set_crs(epsg=4326, inplace=True)
            else:
                gdf = gdf.to_crs(epsg=4326)
            return gdf, None
        except Exception as e:
            return None, f"Error reading zipped shapefile: {str(e)}"
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
    elif file_name.endswith(('.geojson', '.gpkg', '.json')):
        with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file_name)[1]) as tmp:
            tmp.write(uploaded_file.read())
            tmp_path = tmp.name
        try:
            gdf = gpd.read_file(tmp_path, engine="pyogrio")
            if gdf.crs is None:
                gdf.set_crs(epsg=4326, inplace=True)
            else:
                gdf = gdf.to_crs(epsg=4326)
            return gdf, None
        except Exception as e:
            return None, f"Error reading file: {str(e)}"
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
    elif file_name.endswith(('.csv', '.xlsx', '.xls')):
        try:
            if file_name.endswith('.csv'):
                # Try reading with utf-8 first, fallback to latin-1
                try:
                    df = pd.read_csv(uploaded_file, encoding='utf-8')
                except UnicodeDecodeError:
                    uploaded_file.seek(0)
                    df = pd.read_csv(uploaded_file, encoding='latin-1')
            else:
                df = pd.read_excel(uploaded_file)
                
            lat_col, lon_col = detect_lat_lon_cols(df.columns)
            
            # Put in session state so user can modify if necessary
            suffix = "_vil" if is_village else "_bld"
            if f"lat_col{suffix}" not in st.session_state:
                st.session_state[f"lat_col{suffix}"] = lat_col
            if f"lon_col{suffix}" not in st.session_state:
                st.session_state[f"lon_col{suffix}"] = lon_col
                
            return df, None
        except Exception as e:
            return None, f"Error reading tabular file: {str(e)}"
    else:
        return None, "Unsupported file format."

def generate_simulated_data():
    """
    Generates high-quality simulation datasets centered around Dakar, Senegal.
    Returns (villages_gdf, buildings_gdf)
    """
    # 4 villages in Dakar
    villages = [
        ('Ngor', -17.5122, 14.7505),
        ('Yoff', -17.4715, 14.7602),
        ('Fann', -17.4754, 14.6888),
        ('Medina', -17.4422, 14.7011)
    ]
    
    vill_points = [Point(lon, lat) for _, lon, lat in villages]
    vill_names = [name for name, _, _ in villages]
    vill_gdf = gpd.GeoDataFrame({'nom_vill': vill_names}, geometry=vill_points, crs='EPSG:4326')
    
    # Generate buildings clustered around these villages
    bld_points = []
    bld_villages = []
    
    # Define building densities
    np.random.seed(101) # Set seed for consistent and realistic simulation
    densities = [120, 80, 150, 200] # Number of buildings per village
    spreads = [0.004, 0.005, 0.003, 0.004] # Gaussian spread of buildings around village center
    
    bld_idx = 1
    for (name, lon, lat), density, spread in zip(villages, densities, spreads):
        lons = np.random.normal(lon, spread, density)
        lats = np.random.normal(lat, spread, density)
        for lo, la in zip(lons, lats):
            bld_points.append(Point(lo, la))
            bld_villages.append(f"Ménage_SIM_{bld_idx:04d}")
            bld_idx += 1
            
    bld_gdf = gpd.GeoDataFrame({'id_bat': bld_villages}, geometry=bld_points, crs='EPSG:4326')
    
    return vill_gdf, bld_gdf


# --- GEOPROCESSING PIPELINE ---

def create_catchment_polygons(villages_gdf, search_radius_m, name_field, utm_epsg):
    """
    Generates bounded, non-overlapping catchment polygons for villages.
    If villages are already Polygons/MultiPolygons, uses them directly.
    If they are Points, uses buffer + Voronoi intersection.
    """
    # Project to metric coordinate system
    villages_utm = villages_gdf.to_crs(epsg=utm_epsg)
    
    # Check if geometries are polygons
    geom_types = villages_utm.geometry.geom_type.unique()
    is_polygon = any('Polygon' in t for t in geom_types)
    
    if is_polygon:
        # Already polygon, return it directly
        # But make sure name_field is present and geometries are clean
        villages_utm['geometry'] = villages_utm.geometry.make_valid()
        return villages_utm
        
    # If point geometries, perform Buffer + Voronoi intersection
    # 1. Circular buffers
    buffers = villages_utm.geometry.buffer(search_radius_m)
    
    # 2. Voronoi partition
    if len(villages_utm) >= 2:
        multipoint = MultiPoint(villages_utm.geometry.tolist())
        vor = voronoi_diagram(multipoint)
        
        catchments = []
        for idx, row in villages_utm.iterrows():
            p = row.geometry
            buf = buffers.iloc[idx]
            
            # Find the Voronoi cell containing the village point
            matched_cell = None
            for cell in vor.geoms:
                if cell.contains(p) or cell.distance(p) < 1e-9:
                    matched_cell = cell
                    break
            
            if matched_cell is not None:
                # Intersect buffer with Voronoi cell
                catchment = buf.intersection(matched_cell)
                # Keep valid polygons only
                if not catchment.is_valid:
                    catchment = catchment.make_valid()
                catchments.append(catchment)
            else:
                catchments.append(buf) # Fallback to buffer only
    else:
        # If 1 village point, catchment is just the circular buffer
        catchments = list(buffers)
        
    catchments_utm = gpd.GeoDataFrame(villages_utm.copy(), geometry=catchments, crs=f"EPSG:{utm_epsg}")
    return catchments_utm


def sample_village_buildings(group_df, sample_size, min_dist_m, name_field, relax_constraint=True):
    """
    Core sampling logic with adaptive distance constraint relaxation.
    """
    points = list(group_df.geometry)
    v_name = group_df[name_field].iloc[0]
    
    # Cas grappe exclue (taille personnalisée n = 0) : aucun point sélectionné
    if sample_size is None or int(sample_size) <= 0:
        res = group_df.iloc[0:0].copy()
        res['actual_dist_constraint'] = pd.Series(dtype=float)
        res['sampling_status'] = pd.Series(dtype=str)
        return res

    # If building count is less than or equal to requested sample size, select all buildings
    if len(points) <= sample_size:
        res = group_df.copy()
        res['actual_dist_constraint'] = 0.0
        res['sampling_status'] = 'All Buildings Selected'
        return res
        
    # Shuffle buildings randomly to ensure equal probability of selection
    np.random.seed() # ensures true randomness on each run
    shuffled_indices = np.random.permutation(len(points))
    shuffled_points = [points[i] for i in shuffled_indices]
    shuffled_rows = group_df.iloc[shuffled_indices].copy()
    
    current_min_dist = min_dist_m
    attempts = 0
    max_attempts = 15
    
    selected_indices = []
    selected_geoms = []
    
    while current_min_dist >= 1.5 and attempts < max_attempts:
        selected_indices = []
        selected_geoms = []
        
        for i, geom in enumerate(shuffled_points):
            is_valid = True
            for sel_geom in selected_geoms:
                if geom.distance(sel_geom) < current_min_dist:
                    is_valid = False
                    break
            if is_valid:
                selected_indices.append(i)
                selected_geoms.append(geom)
            if len(selected_geoms) == sample_size:
                break
                
        # If target size is met, or relaxation is disabled, exit
        if len(selected_geoms) == sample_size or not relax_constraint:
            break
            
        # Relax constraint: reduce minimum distance by 15% on each try
        current_min_dist *= 0.85
        attempts += 1
        
    selected_df = shuffled_rows.iloc[selected_indices].copy()
    selected_df['actual_dist_constraint'] = current_min_dist
    
    if len(selected_geoms) == sample_size:
        selected_df['sampling_status'] = 'Target Achieved'
    else:
        selected_df['sampling_status'] = 'Partial Sample (Insufficient points with spacing)'
        
    return selected_df


def compute_building_counts_preview(villages_gdf, buildings_gdf, search_radius_m, name_field):
    """
    Compte les bâtiments par grappe AVANT le tirage (mêmes catchments et
    même jointure spatiale que l'étape d'échantillonnage).

    Sert au tableau de planification « personnalisé par grappe » : connaître
    N (bâtiments disponibles) pour fixer un n réaliste <= N, et calculer le
    n requis pour la marge d'erreur cible. Retourne {} en cas d'échec
    (l'interface bascule alors sur des tailles absolues sans référence N).
    """
    try:
        utm_epsg = get_utm_epsg(villages_gdf)
        catchments_utm = create_catchment_polygons(
            villages_gdf, search_radius_m, name_field, utm_epsg)
        buildings_utm = buildings_gdf.to_crs(epsg=utm_epsg)

        tmp_vil_name = "_vil_name_join_tmp"
        buildings_for_join = buildings_utm.copy()
        if name_field in buildings_for_join.columns:
            buildings_for_join = buildings_for_join.rename(
                columns={name_field: "_bld_" + str(name_field)})
        catchments_for_join = catchments_utm[[name_field, 'geometry']].rename(
            columns={name_field: tmp_vil_name})
        joined = gpd.sjoin(buildings_for_join, catchments_for_join,
                           how="inner", predicate="intersects")
        if tmp_vil_name in joined.columns:
            if name_field in joined.columns:
                joined = joined.drop(columns=[name_field])
            joined = joined.rename(columns={tmp_vil_name: name_field})
        if 'index_right' in joined.columns:
            joined = joined.drop(columns='index_right')

        counts = joined.groupby(name_field).size().to_dict()
        # Toutes les grappes présentes, même sans bâtiment (N = 0)
        result = {str(v): 0 for v in catchments_utm[name_field].unique()}
        for v, c in counts.items():
            result[str(v)] = int(c)
        return result
    except Exception:
        return {}


def get_cached_building_counts(villages_gdf, buildings_gdf, name_field, search_radius_m):
    """
    Version cachée (session Streamlit) du comptage pré-tirage : les
    catchments + la jointure spatiale ne sont recalculés que si les données
    ou le rayon/polygones changent.
    """
    try:
        vill_names_key = tuple(str(v) for v in villages_gdf[name_field].tolist())
    except Exception:
        vill_names_key = (str(len(villages_gdf)),)
    cache_key = (vill_names_key, int(len(buildings_gdf)),
                 float(search_radius_m), str(name_field))
    cached = st.session_state.get('preview_counts_cache')
    if cached is not None and cached.get('key') == cache_key:
        return cached['counts']
    counts = compute_building_counts_preview(
        villages_gdf, buildings_gdf, search_radius_m, name_field)
    st.session_state['preview_counts_cache'] = {'key': cache_key, 'counts': counts}
    return counts


# --- FILE FORMAT GENERATORS ---

def save_gpx_by_village(gdf_wgs84, name_field, output_folder):
    """
    Saves individual GPX files for OsmAnd, grouped and named by village.
    """
    gpx_dir = os.path.join(output_folder, "gpx_exports")
    os.makedirs(gpx_dir, exist_ok=True)
    
    grouped = gdf_wgs84.groupby(name_field)
    generated_files = []
    
    for village_name, group in grouped:
        safe_name = "".join([c if c.isalnum() or c in "._-" else "_" for c in str(village_name)])
        filename = f"{safe_name}_echantillon.gpx"
        filepath = os.path.join(gpx_dir, filename)
        
        gpx = gpxpy.gpx.GPX()
        gpx.name = f"Echantillon - {village_name}"
        gpx.description = f"Points d'echantillonnage pour le village {village_name}"
        
        for idx, (_, row) in enumerate(group.iterrows()):
            p = row.geometry
            wpt_name = f"{safe_name}_{idx+1:02d}"
            desc = f"Village: {village_name}"
            if 'dist_m' in row:
                desc += f" | Spacing: {row['dist_m']:.1f}m"
            if 'lat' in row and 'lon' in row:
                desc += f" | Lat/Lon: {row['lat']:.5f}, {row['lon']:.5f}"
                
            waypoint = gpxpy.gpx.GPXWaypoint(
                latitude=p.y,
                longitude=p.x,
                name=wpt_name,
                description=desc
            )
            gpx.waypoints.append(waypoint)
            
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(gpx.to_xml())
            
        generated_files.append((filename, filepath))
        
    return generated_files


def save_kml_by_village(gdf_wgs84, name_field, output_folder):
    """
    Saves individual KML files for Google Earth, grouped and named by village.
    """
    kml_dir = os.path.join(output_folder, "kml_exports")
    os.makedirs(kml_dir, exist_ok=True)
    
    grouped = gdf_wgs84.groupby(name_field)
    generated_files = []
    
    for village_name, group in grouped:
        safe_name = "".join([c if c.isalnum() or c in "._-" else "_" for c in str(village_name)])
        filename = f"{safe_name}_echantillon.kml"
        filepath = os.path.join(kml_dir, filename)
        
        kml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2">
  <Document>
    <name>Echantillon - {village_name}</name>
    <description>Points d'echantillonnage pour le village {village_name}</description>
    <Style id="redPin">
      <IconStyle>
        <scale>1.1</scale>
        <Icon>
          <href>http://maps.google.com/mapfiles/kml/paddle/red-circle.png</href>
        </Icon>
        <hotSpot x="32" y="1" xunits="pixels" yunits="pixels"/>
      </IconStyle>
    </Style>
    <Folder>
      <name>{village_name}</name>
"""
        for idx, (_, row) in enumerate(group.iterrows()):
            p = row.geometry
            wpt_name = f"{safe_name}_{idx+1:02d}"
            desc = f"Village: {village_name}"
            if 'dist_m' in row:
                desc += f" | Distance minimum de securite : {row['dist_m']:.1f}m"
            if 'lat' in row and 'lon' in row:
                desc += f" | Coordonnees : {row['lat']:.5f}, {row['lon']:.5f}"
                
            kml_content += f"""      <Placemark>
        <name>{wpt_name}</name>
        <description>{desc}</description>
        <styleUrl>#redPin</styleUrl>
        <Point>
          <coordinates>{p.x},{p.y},0</coordinates>
        </Point>
      </Placemark>
"""
        kml_content += """    </Folder>
  </Document>
</kml>"""
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(kml_content)
            
        generated_files.append((filename, filepath))
        
    return generated_files


def generate_html_report(summary_stats, village_details, lang,
                         quality_per_cluster=None, quality_global=None,
                         stats_params=None):
    """
    Generates a beautifully designed HTML summary report that is printer-friendly (PDF ready).
    """
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    
    title = "Rapport de Synthèse d'Échantillonnage Spatial" if lang == 'fr' else "Spatial Sampling Summary Report"
    date_lbl = "Généré le" if lang == 'fr' else "Generated on"
    methodology_title = "Méthodologie d'Échantillonnage" if lang == 'fr' else "Sampling Methodology"
    summary_title = "Statistiques Globales" if lang == 'fr' else "Global Statistics"
    details_title = "Détails par Village / Grappe" if lang == 'fr' else "Details by Village / Cluster"
    instructions_title = "Guide d'Utilisation Terrain" if lang == 'fr' else "Field Operations Guide"
    
    # Methodology description
    if lang == 'fr':
        methodology_desc = """
        Cet échantillonnage a été réalisé à l'aide d'algorithmes spatiaux avancés. 
        Pour chaque village, une aire d'influence (catchment) a été délimitée (soit par des limites de polygones fournies, 
        soit automatiquement via l'intersection de tampons de recherche et de polygones de Voronoi/Thiessen). 
        Ensuite, un processus spatial aléatoire contraint par une distance minimale a sélectionné des bâtiments uniques (ménages) 
        afin d'éviter les biais de regroupement spatial (clustering), assurant une représentativité épidémiologique optimale.
        """
        osmand_guide_html = """
        <h4>📱 Importation dans OsmAnd (Navigation Hors-ligne)</h4>
        <ol>
            <li>Transférez les fichiers GPX du dossier <code>gpx_exports</code> vers les téléphones des enquêteurs (par USB, e-mail, WhatsApp, ou Google Drive).</li>
            <li>Ouvrez OsmAnd sur le téléphone.</li>
            <li>Allez dans <strong>Menu ☰ ➔ Mes lieux ➔ Traces</strong>.</li>
            <li>Cliquez sur le bouton d'import <strong>+</strong> et sélectionnez les fichiers GPX copiés.</li>
            <li>Les ménages ciblés s'affichent sous forme d'étoiles sur la carte offline. Sélectionnez un point et cliquez sur <strong>Naviguer</strong> pour vous y rendre directement.</li>
        </ol>
        """
        ge_guide_html = """
        <h4>💻 Importation dans Google Earth (KML)</h4>
        <ol>
            <li>Double-cliquez sur les fichiers KML du dossier <code>kml_exports</code>.</li>
            <li>Google Earth s'ouvrira automatiquement et affichera les points de ménages sur l'imagerie satellite en 3D.</li>
            <li>Cette étape permet de valider visuellement si le point tombe bien sur un bâtiment réel et d'en évaluer l'accessibilité.</li>
        </ol>
        """
    else:
        methodology_desc = """
        This sampling was conducted using advanced spatial geoprocessing. 
        For each village, a zone of influence (catchment area) was delineated (either using user-provided boundaries, 
        or automatically generated via the intersection of circular buffers and Voronoi/Thiessen polygons). 
        Then, a spatially constrained random process with a minimum distance threshold selected unique rooftops (households). 
        This prevents clustering and spatial bias, ensuring optimal epidemiological representation.
        """
        osmand_guide_html = """
        <h4>📱 Import to OsmAnd (Offline Navigation)</h4>
        <ol>
            <li>Transfer the GPX files from the <code>gpx_exports</code> folder to the surveyors' phones (via USB, email, WhatsApp, or Google Drive).</li>
            <li>Open OsmAnd on the phone.</li>
            <li>Navigate to <strong>Menu ☰ ➔ My Places ➔ Tracks</strong>.</li>
            <li>Click the import button <strong>+</strong> and select the copied GPX files.</li>
            <li>The selected target households will appear as star icons on your offline map. Select any point and click <strong>Navigate</strong> to walk or drive directly to it.</li>
        </ol>
        """
        ge_guide_html = """
        <h4>💻 Import to Google Earth (KML)</h4>
        <ol>
            <li>Double-click on any KML file in the <code>kml_exports</code> folder.</li>
            <li>Google Earth will open and overlay the sampled households directly onto high-resolution 3D satellite imagery.</li>
            <li>This enables office-based validation of whether the selected point lands on a real building and assesses physical accessibility.</li>
        </ol>
        """

    # --- Section qualité statistique (optionnelle) ---------------------------
    quality_section_html = ""
    if quality_per_cluster is not None and quality_global is not None:
        import html as _html
        sp = stats_params or {}
        p_txt = sp.get('p_anticipated_pct', 50)
        conf_txt = sp.get('confidence_pct', 95)
        margin_txt = sp.get('target_margin_pct', 10)
        if lang == 'fr':
            q_title = "Qualité Statistique de l'Échantillon"
            q_intro = (
                f"Marge d'erreur attendue pour l'estimation d'une proportion "
                f"anticipée p = {_html.escape(str(p_txt))} % (IC à {conf_txt} %, "
                f"correction pour population finie). Marge cible : {margin_txt} %. "
                f"n requis = taille nécessaire par grappe pour atteindre cette marge "
                f"(formule de Cochran). L'écart-type entre grappes mesure "
                f"l'hétérogénéité des tailles d'échantillon."
            )
            q_headers = ["Grappe", "N dispo", "n cible", "n obtenu", "Fraction %",
                         "ME %", "n requis", "Marge cible", "Dist. NN moy. (m)"]
            q_ok, q_ko = "✅ Atteinte", "⚠️ Dépassée"
            q_nn_title = "Couverture spatiale (distances au plus proche voisin)"
        else:
            q_title = "Statistical Quality of the Sample"
            q_intro = (
                f"Expected margin of error for estimating an anticipated proportion "
                f"p = {_html.escape(str(p_txt))}% ({conf_txt}% CI, finite population "
                f"correction). Target margin: {margin_txt}%. n required = size needed "
                f"per cluster to meet this margin (Cochran's formula). The "
                f"between-cluster standard deviation measures sample-size heterogeneity."
            )
            q_headers = ["Cluster", "N avail.", "n target", "n achieved", "Fraction %",
                         "ME %", "n required", "Target margin", "NN dist. mean (m)"]
            q_ok, q_ko = "✅ Met", "⚠️ Exceeded"
            q_nn_title = "Spatial coverage (nearest-neighbour distances)"

        def _fmt_cell(v, dec=1):
            if v is None or (isinstance(v, float) and pd.isna(v)):
                return "—"
            return f"{float(v):.{dec}f}".replace(".", ",")

        q_rows_html = ""
        for _, row in quality_per_cluster.iterrows():
            ok_txt = q_ok if row.get('marge_cible_ok') else q_ko
            q_rows_html += f"""
        <tr>
            <td><strong>{_html.escape(str(row['Village']))}</strong></td>
            <td>{int(row['N_dispo'])}</td>
            <td>{int(row['n_cible'])}</td>
            <td>{int(row['n_obtenu'])}</td>
            <td>{_fmt_cell(row['fraction_%'])}</td>
            <td><strong>{_fmt_cell(row['ME_%'])}</strong></td>
            <td>{int(row['n_requis']) if pd.notna(row['n_requis']) else '—'}</td>
            <td>{ok_txt}</td>
            <td>{_fmt_cell(row['NN_moy_m'], 0)} ± {_fmt_cell(row['NN_ecarttype_m'], 0)}</td>
        </tr>
        """

        nn_mean = quality_global.get('NN_moy_m')
        nn_std = quality_global.get('NN_ecarttype_m')
        nn_txt = ""
        if nn_mean is not None and pd.notna(nn_mean):
            nn_txt = (f"<p><em>{q_nn_title} : {_fmt_cell(nn_mean, 1)} m ± "
                      f"{_fmt_cell(nn_std, 1)} m (écart-type).</em></p>")
        quality_section_html = f"""
        <div class="section-title">{q_title}</div>
        <div class="methodology-box">{q_intro}</div>
        {nn_txt}
        <table>
            <thead>
                <tr>
                    <th>{q_headers[0]}</th><th>{q_headers[1]}</th><th>{q_headers[2]}</th>
                    <th>{q_headers[3]}</th><th>{q_headers[4]}</th><th>{q_headers[5]}</th>
                    <th>{q_headers[6]}</th><th>{q_headers[7]}</th><th>{q_headers[8]}</th>
                </tr>
            </thead>
            <tbody>
                {q_rows_html}
            </tbody>
        </table>
        """
    # --- Fin section qualité --------------------------------------------------

    # Generate table rows
    table_rows_html = ""
    for idx, row in village_details.iterrows():
        status_color = "#2ecc71" if row['Status'] == 'Target Achieved' or row['Status'] == 'Target Achieved' or 'Achieved' in row['Status'] or 'succ' in row['Status'].lower() else "#f1c40f"
        if row['Status'] == 'All Buildings Selected':
            status_color = "#3498db"
            
        table_rows_html += f"""
        <tr>
            <td><strong>{row['Village']}</strong></td>
            <td>{row['Available Buildings']}</td>
            <td>{row['Target']}</td>
            <td>{row['Sampled']}</td>
            <td>{row['Final Distance (m)']:.1f} m</td>
            <td><span style="background-color: {status_color}; color: white; padding: 3px 8px; border-radius: 12px; font-size: 0.85em; font-weight: bold;">{row['Status']}</span></td>
        </tr>
        """

    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>{title}</title>
        <style>
            body {{
                font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif;
                color: #2c3e50;
                line-height: 1.6;
                margin: 0;
                padding: 40px;
                background-color: #fcfcfc;
            }}
            .header {{
                border-bottom: 3px solid #1abc9c;
                padding-bottom: 20px;
                margin-bottom: 30px;
                display: flex;
                justify-content: space-between;
                align-items: center;
            }}
            .header h1 {{
                color: #1a5276;
                margin: 0 0 10px 0;
                font-size: 2.2em;
            }}
            .header .meta {{
                font-size: 0.9em;
                color: #7f8c8d;
            }}
            .section-title {{
                color: #1a5276;
                border-bottom: 1.5px solid #d5dbdb;
                padding-bottom: 8px;
                margin-top: 40px;
                margin-bottom: 20px;
                font-size: 1.4em;
            }}
            .card-container {{
                display: flex;
                gap: 20px;
                margin-bottom: 30px;
            }}
            .card {{
                flex: 1;
                background: white;
                border: 1px solid #e5e8e8;
                border-radius: 8px;
                padding: 20px;
                text-align: center;
                box-shadow: 0 2px 4px rgba(0,0,0,0.02);
            }}
            .card .value {{
                font-size: 2.2em;
                font-weight: bold;
                color: #1abc9c;
                margin-top: 10px;
            }}
            .card .label {{
                font-size: 0.9em;
                color: #7f8c8d;
                text-transform: uppercase;
                letter-spacing: 1px;
            }}
            table {{
                width: 100%;
                border-collapse: collapse;
                margin-bottom: 30px;
                background: white;
                border-radius: 8px;
                overflow: hidden;
                box-shadow: 0 2px 4px rgba(0,0,0,0.02);
            }}
            th, td {{
                padding: 12px 15px;
                text-align: left;
                border-bottom: 1px solid #e5e8e8;
            }}
            th {{
                background-color: #1a5276;
                color: white;
                font-weight: bold;
                text-transform: uppercase;
                font-size: 0.85em;
                letter-spacing: 0.5px;
            }}
            tr:hover {{
                background-color: #f8f9f9;
            }}
            .methodology-box {{
                background-color: #ebf5fb;
                border-left: 5px solid #3498db;
                padding: 15px 20px;
                border-radius: 4px;
                font-style: italic;
                margin-bottom: 30px;
            }}
            .guide-container {{
                display: flex;
                gap: 30px;
                margin-top: 20px;
            }}
            .guide-block {{
                flex: 1;
                background-color: #f4f6f7;
                padding: 20px;
                border-radius: 8px;
                border-top: 4px solid #1abc9c;
            }}
            .guide-block h4 {{
                margin-top: 0;
                color: #1a5276;
                font-size: 1.1em;
            }}
            .footer {{
                margin-top: 60px;
                text-align: center;
                font-size: 0.85em;
                color: #95a5a6;
                border-top: 1px solid #e5e8e8;
                padding-top: 20px;
            }}
            @media print {{
                body {{
                    background: white;
                    padding: 0;
                }}
                .guide-block {{
                    page-break-inside: avoid;
                }}
                tr {{
                    page-break-inside: avoid;
                }}
            }}
        </style>
    </head>
    <body>
        <div class="header">
            <div>
                <h1>{title}</h1>
                <div class="meta">{date_lbl} : {now_str} | Outil d'Échantillonnage Spatial Constraint</div>
            </div>
            <div style="font-size: 2.5em; color: #1abc9c;">🌍</div>
        </div>

        <div class="section-title">{methodology_title}</div>
        <div class="methodology-box">
            {methodology_desc}
        </div>

        <div class="section-title">{summary_title}</div>
        <div class="card-container">
            <div class="card">
                <div class="label">{summary_stats['label_vil']}</div>
                <div class="value" style="color: #1a5276;">{summary_stats['villages']}</div>
            </div>
            <div class="card">
                <div class="label">{summary_stats['label_bld']}</div>
                <div class="value" style="color: #7f8c8d;">{summary_stats['buildings']}</div>
            </div>
            <div class="card">
                <div class="label">{summary_stats['label_sampled']}</div>
                <div class="value" style="color: #1abc9c;">{summary_stats['sampled']}</div>
            </div>
            <div class="card">
                <div class="label">{summary_stats['label_success']}</div>
                <div class="value" style="color: #2ecc71;">{summary_stats['success_rate']:.1f}%</div>
            </div>
        </div>

        {quality_section_html}

        <div class="section-title">{details_title}</div>
        <table>
            <thead>
                <tr>
                    <th>{summary_stats['table_header_vil']}</th>
                    <th>{summary_stats['table_header_bld']}</th>
                    <th>{summary_stats['table_header_target']}</th>
                    <th>{summary_stats['table_header_sampled']}</th>
                    <th>{summary_stats['table_header_dist']}</th>
                    <th>{summary_stats['table_header_status']}</th>
                </tr>
            </thead>
            <tbody>
                {table_rows_html}
            </tbody>
        </table>

        <div class="section-title">{instructions_title}</div>
        <div class="guide-container">
            <div class="guide-block">
                {osmand_guide_html}
            </div>
            <div class="guide-block">
                {ge_guide_html}
            </div>
        </div>

        <div class="footer">
            Conception : Pratisig Consulting Services • Assistance / Contact : Youssoupha Mbodji (pratisig.consulting@gmail.com) • Destiné aux équipes d'épidémiologie, d'enquête et de vaccination de terrain.
        </div>
    </body>
    </html>
    """
    return html_content


def create_results_zip(export_gdf, name_field, output_folder, summary_stats, village_details, lang,
                       quality_per_cluster=None, quality_global=None, stats_params=None):
    """
    Packs all outputs (Shapefile, GeoJSON, GPX exports, KML exports, Excel table, HTML report) into a single ZIP file in memory.
    """
    zip_buffer = io.BytesIO()
    
    with zipfile.ZipFile(zip_buffer, "a", zipfile.ZIP_DEFLATED, False) as zip_file:
        # 1. GeoJSON
        geojson_str = export_gdf.to_json()
        zip_file.writestr("geojson/echantillon_spatial.geojson", geojson_str)
        
        # 2. Shapefile (Temporary write and add to ZIP)
        with tempfile.TemporaryDirectory() as tmpdir:
            shp_path = os.path.join(tmpdir, "echantillon_spatial.shp")
            # Convert any object columns to string to prevent fiona errors
            gdf_shp = export_gdf.copy()
            for col in gdf_shp.columns:
                if col != 'geometry' and gdf_shp[col].dtype == 'object':
                    gdf_shp[col] = gdf_shp[col].astype(str)
            gdf_shp.to_file(shp_path, driver="ESRI Shapefile", engine="pyogrio")
            
            for file_name in os.listdir(tmpdir):
                file_path = os.path.join(tmpdir, file_name)
                zip_file.write(file_path, f"shapefile/{file_name}")
                
        # 3. GPX Folder
        gpx_files = save_gpx_by_village(export_gdf, name_field, output_folder)
        for fname, fpath in gpx_files:
            zip_file.write(fpath, f"gpx_exports/{fname}")
            
        # 4. KML Folder
        kml_files = save_kml_by_village(export_gdf, name_field, output_folder)
        for fname, fpath in kml_files:
            zip_file.write(fpath, f"kml_exports/{fname}")
            
        # 5. Excel Coordinate List (+ feuille qualité statistique si disponible)
        excel_df = pd.DataFrame(export_gdf.drop(columns='geometry'))
        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine='openpyxl') as writer:
            excel_df.to_excel(writer, index=False, sheet_name="Echantillon")
            if quality_per_cluster is not None and not quality_per_cluster.empty:
                quality_per_cluster.to_excel(
                    writer, index=False, sheet_name="Qualite_echantillon")
        zip_file.writestr("coordonnees_echantillon.xlsx", excel_buffer.getvalue())

        # 5bis. Statistiques de qualité par grappe (CSV)
        if quality_per_cluster is not None and not quality_per_cluster.empty:
            csv_content = quality_per_cluster.to_csv(
                index=False, sep=";",
                decimal="," if lang == 'fr' else ".").encode("utf-8-sig")
            zip_file.writestr("statistiques_qualite.csv", csv_content)

        # 6. HTML Summary Report
        html_report_content = generate_html_report(
            summary_stats, village_details, lang,
            quality_per_cluster=quality_per_cluster,
            quality_global=quality_global, stats_params=stats_params)
        zip_file.writestr("rapport_echantillonnage.html", html_report_content)
        
    return zip_buffer.getvalue()


# --- STREAMLIT MAIN APPLICATION ---

def main():
    # Detect language choice
    if 'lang' not in st.session_state:
        st.session_state.lang = 'fr' # Default to French
        
    # Language Toggle in Sidebar
    lang_sel = st.sidebar.selectbox(
        TRANSLATIONS[st.session_state.lang]['lang_selector'],
        options=["Français", "English"],
        index=0 if st.session_state.lang == 'fr' else 1
    )
    
    # Update Language in state
    new_lang = 'fr' if lang_sel == "Français" else 'en'
    if new_lang != st.session_state.lang:
        st.session_state.lang = new_lang
        st.rerun()
        
    lang = st.session_state.lang
    texts = TRANSLATIONS[lang]
    
    # Main Header
    st.title(texts['title'])
    st.caption(f"**{texts['subtitle']}**")
    
    # Intro/Description
    st.info(texts['intro_desc'])
    
    # Sidebar - Data source selection
    st.sidebar.header(f"📂 {texts['mode_selector']}")
    data_mode = st.sidebar.radio(
        "",
        options=[texts['real_data'], texts['sim_data']],
        index=0
    )
    
    # Initialize variables
    villages_df = None
    buildings_df = None
    is_simulation = data_mode == texts['sim_data']
    
    if is_simulation:
        st.sidebar.success("💡 Données de simulation activées.")
        villages_df, buildings_df = generate_simulated_data()
        st.sidebar.info(f"📍 Villages : {len(villages_df)} | Toîts : {len(buildings_df)}")
    else:
        # File uploaders for user's own data
        st.sidebar.subheader(f"🏠 {texts['load_bld']}")
        bld_file = st.sidebar.file_opener = st.sidebar.file_uploader(
            texts['load_bld'],
            type=['zip', 'geojson', 'gpkg', 'csv', 'xlsx', 'xls'],
            help=texts['load_bld_help']
        )
        
        st.sidebar.subheader(f"📍 {texts['load_vil']}")
        vil_file = st.sidebar.file_uploader(
            texts['load_vil'],
            type=['zip', 'geojson', 'gpkg', 'csv', 'xlsx', 'xls'],
            help=texts['load_vil_help']
        )
        
        if bld_file:
            buildings_df, bld_err = load_spatial_data(bld_file, bld_file.name, is_village=False)
            if bld_err:
                st.sidebar.error(bld_err)
            elif isinstance(buildings_df, pd.DataFrame) and not isinstance(buildings_df, gpd.GeoDataFrame):
                # Tabular file, need lat/lon mapping
                st.sidebar.warning("📊 Bâtiments : Fichier tabulaire détecté.")
                lat_col_bld = st.sidebar.selectbox(texts['bld_col_lat'], options=buildings_df.columns, key="lat_col_bld")
                lon_col_bld = st.sidebar.selectbox(texts['bld_col_lon'], options=buildings_df.columns, key="lon_col_bld")
                if lat_col_bld and lon_col_bld:
                    buildings_df = gpd.GeoDataFrame(
                        buildings_df,
                        geometry=gpd.points_from_xy(buildings_df[lon_col_bld], buildings_df[lat_col_bld]),
                        crs="EPSG:4326"
                    )
            elif isinstance(buildings_df, gpd.GeoDataFrame):
                st.sidebar.success(f"✅ Bâtiments chargés : {len(buildings_df)} points")
                
        if vil_file:
            villages_df, vil_err = load_spatial_data(vil_file, vil_file.name, is_village=True)
            if vil_err:
                st.sidebar.error(vil_err)
            elif isinstance(villages_df, pd.DataFrame) and not isinstance(villages_df, gpd.GeoDataFrame):
                st.sidebar.warning("📊 Villages : Fichier tabulaire détecté.")
                lat_col_vil = st.sidebar.selectbox(texts['vil_col_lat'], options=villages_df.columns, key="lat_col_vil")
                lon_col_vil = st.sidebar.selectbox(texts['vil_col_lon'], options=villages_df.columns, key="lon_col_vil")
                if lat_col_vil and lon_col_vil:
                    villages_df = gpd.GeoDataFrame(
                        villages_df,
                        geometry=gpd.points_from_xy(villages_df[lon_col_vil], villages_df[lat_col_vil]),
                        crs="EPSG:4326"
                    )
            elif isinstance(villages_df, gpd.GeoDataFrame):
                st.sidebar.success(f"✅ Villages chargés : {len(villages_df)} entités")
                
    # Conversion automatique et intelligente des polygones de bâtiments en centroids (Points)
    if buildings_df is not None and isinstance(buildings_df, gpd.GeoDataFrame):
        geom_types = buildings_df.geometry.geom_type.unique()
        is_polygon = any('Polygon' in t for t in geom_types)
        if is_polygon:
            # En GeoPandas, .centroid calcule automatiquement le centre de gravité géométrique de chaque polygone
            buildings_df['geometry'] = buildings_df.geometry.centroid
            st.sidebar.info("💡 Emprises de bâtiments (Polygones) détectées ! Conversion automatique en points (centroids) réussie.")

    # Proceed only if both datasets are successfully loaded
    if villages_df is not None and buildings_df is not None:
        
        # Select Village Name Field dynamically from loaded columns
        st.sidebar.subheader("🏷️ Attributs")
        name_fields = list(villages_df.columns)
        if 'geometry' in name_fields:
            name_fields.remove('geometry')
            
        # Try to pre-select a logical name column
        default_idx = 0
        name_candidates = ['nom_vill', 'nom', 'name', 'village', 'locality', 'localite', 'village_name', 'nom_village', 'site']
        for cand in name_candidates:
            cols_lower = [c.lower() for c in name_fields]
            if cand in cols_lower:
                default_idx = cols_lower.index(cand)
                break
                
        name_field = st.sidebar.selectbox(
            texts['vil_name_field'],
            options=name_fields,
            index=default_idx
        )
        
        # Sampling Parameters Section
        st.sidebar.header(f"🎯 {texts['params_header']}")
        
        # Check village geometry type
        geom_types = villages_df.geometry.geom_type.unique()
        is_polygon = any('Polygon' in t for t in geom_types)
        
        if not is_polygon:
            search_radius_m = st.sidebar.slider(
                texts['radius_lbl'],
                min_value=100,
                max_value=5000,
                value=1000,
                step=100,
                help=texts['radius_help']
            )
        else:
            search_radius_m = 1000.0 # Not used for polygons
            st.sidebar.info("💡 Polygones de village détectés. Les limites officielles seront utilisées à la place du rayon tampon.")
            
        min_dist_m = st.sidebar.slider(
            texts['dist_lbl'],
            min_value=0,
            max_value=300,
            value=25,
            step=5,
            help=texts['dist_help']
        )
        
        # --- Paramètres de précision statistique (dimensionnement) -----------
        # Ils servent à calculer, pour chaque grappe, la marge d'erreur
        # attendue et la taille requise (Cochran + population finie), et à
        # pré-remplir le tableau personnalisé par grappe. Ils s'affichent
        # aussi dans la section qualité sous la carte des résultats.
        st.sidebar.subheader(texts['stats_subheader'])
        p_anticipated_pct = st.sidebar.slider(
            texts['p_anticipated_lbl'],
            min_value=5, max_value=50, value=50, step=5,
            help=texts['p_anticipated_help']
        )
        confidence_pct = st.sidebar.selectbox(
            texts['confidence_lbl'],
            options=[90, 95, 99], index=1
        )
        target_margin_pct = st.sidebar.slider(
            texts['margin_target_lbl'],
            min_value=2, max_value=25, value=10, step=1,
            help=texts['margin_target_help']
        )
        stats_params = {
            'p_anticipated_pct': p_anticipated_pct,
            'confidence_pct': confidence_pct,
            'target_margin_pct': target_margin_pct,
            'p_anticipated': p_anticipated_pct / 100.0,
            'confidence': confidence_pct / 100.0,
            'target_margin': target_margin_pct / 100.0,
        }

        sampling_method = st.sidebar.selectbox(
            texts['method_lbl'],
            options=[texts['fixed_method'], texts['percent_method'],
                     texts['total_method'], texts['custom_method']]
        )

        # Configure sample value input based on selected method
        custom_targets = {}
        custom_default_n = 15
        if sampling_method == texts['fixed_method']:
            sample_val = st.sidebar.number_input(texts['sample_val_lbl'], min_value=1, max_value=500, value=15, step=1)
        elif sampling_method == texts['percent_method']:
            sample_val = st.sidebar.slider(texts['sample_val_lbl'] + " (%)", min_value=1, max_value=100, value=10, step=1)
        elif sampling_method == texts['total_method']:
            sample_val = st.sidebar.number_input(texts['sample_val_lbl'] + " (Total Global)", min_value=10, max_value=10000, value=100, step=10)
        else:
            # --- Méthode personnalisée : une taille propre à chaque grappe ---
            sample_val = None
            custom_default_n = st.sidebar.number_input(
                texts['custom_default_lbl'],
                min_value=1, max_value=10000, value=15, step=1,
                help=texts['custom_table_help']
            )
            # Effectifs disponibles N par grappe (calculés avant tirage, cachés)
            with st.sidebar.spinner("Comptage des bâtiments par grappe..."):
                preview_counts = get_cached_building_counts(
                    villages_df, buildings_df, name_field, search_radius_m)
            st.sidebar.caption(texts['custom_table_help'])

            village_names_custom = [str(v) for v in villages_df[name_field].tolist()]
            rows_custom = []
            for v_name_c in village_names_custom:
                n_disp_c = preview_counts.get(v_name_c)
                if n_disp_c is not None and n_disp_c > 0:
                    n_req_c = sstats.required_sample_size(
                        n_disp_c, p=stats_params['p_anticipated'],
                        margin=stats_params['target_margin'],
                        confidence=stats_params['confidence'])
                else:
                    n_req_c = int(custom_default_n)
                    n_disp_c = 0 if n_disp_c is None else int(n_disp_c)
                rows_custom.append({
                    'Village': v_name_c,
                    'N_dispo': int(n_disp_c),
                    'n_requis (marge cible)': int(n_req_c),
                    # Pré-rempli avec le n requis (dimensionnement Cochran) ;
                    # valeur par défaut seulement si N inconnu/nul.
                    'n_personnalisé': int(n_req_c) if n_disp_c > 0 else int(custom_default_n),
                })
            custom_df_init = pd.DataFrame(rows_custom)

            # Réinitialiser le tableau éditable uniquement si la liste des
            # grappes ou leurs effectifs N changent (pas à chaque rerun,
            # pour ne pas écraser les saisies de l'utilisateur).
            custom_sig = (tuple(village_names_custom),
                          tuple(custom_df_init['N_dispo'].tolist()))
            if st.session_state.get('custom_targets_sig') != custom_sig:
                st.session_state['custom_targets_sig'] = custom_sig
                st.session_state['custom_targets_editor'] = custom_df_init
                st.session_state['custom_stats_sig'] = None  # forcer le calcul n_requis
            # Si p / marge / confiance changent : recalculer la colonne
            # « n_requis » sans toucher aux saisies « n_personnalisé ».
            stats_sig = (stats_params['p_anticipated_pct'],
                         stats_params['target_margin_pct'],
                         stats_params['confidence_pct'])
            if st.session_state.get('custom_stats_sig') != stats_sig:
                st.session_state['custom_stats_sig'] = stats_sig
                stored_custom = st.session_state.get('custom_targets_editor')
                if stored_custom is not None and len(stored_custom) == len(custom_df_init):
                    stored_custom = stored_custom.copy()
                    stored_custom['n_requis (marge cible)'] = \
                        custom_df_init['n_requis (marge cible)'].to_numpy()
                    st.session_state['custom_targets_editor'] = stored_custom
            # Pas de key= sur le data_editor (son état widget est en lecture
            # seule) : les saisies sont conservées via le tampon
            # 'custom_targets_editor' réinjecté à chaque rerun.
            edited_custom = st.sidebar.data_editor(
                st.session_state.get('custom_targets_editor', custom_df_init),
                num_rows='fixed',
                hide_index=True,
                disabled=['Village', 'N_dispo', 'n_requis (marge cible)'],
                column_config={
                    'Village': st.column_config.TextColumn("Grappe / Village"),
                    'N_dispo': st.column_config.NumberColumn(
                        "N_dispo", help="Bâtiments détectés dans la grappe", format="%d"),
                    'n_requis (marge cible)': st.column_config.NumberColumn(
                        "n_requis", help="Taille requise pour la marge cible (Cochran)",
                        format="%d"),
                    'n_personnalisé': st.column_config.NumberColumn(
                        "n_personnalisé", help="Taille choisie pour cette grappe (0 = exclue)",
                        min_value=0, step=1, format="%d"),
                },
                use_container_width=True,
            )
            # Le data_editor écrit son état sous sa propre clé : on synchronise
            # le tampon d'édition pour conserver les saisies entre les reruns.
            st.session_state['custom_targets_editor'] = edited_custom
            oversized = []
            for _, r_c in edited_custom.iterrows():
                v_key = str(r_c['Village'])
                n_choice = int(r_c['n_personnalisé']) if pd.notna(r_c['n_personnalisé']) else 0
                n_choice = max(0, n_choice)
                custom_targets[v_key] = n_choice
                n_disp_c = int(r_c['N_dispo']) if pd.notna(r_c['N_dispo']) else 0
                if n_disp_c > 0 and n_choice > n_disp_c:
                    oversized.append(f"{v_key} (demandé {n_choice} > dispo {n_disp_c})")
            if oversized:
                st.sidebar.warning(
                    "⚠️ Tailles supérieures aux bâtiments disponibles, "
                    "plafonnées au tirage : " + ", ".join(oversized))
            
        relax_constraint = st.sidebar.checkbox(
            texts['relax_lbl'],
            value=True,
            help=texts['relax_help']
        )
        
        # Target Map Display Config (Performance Optimization)
        st.sidebar.subheader("🎨 Affichage de la Carte")
        show_bld_on_map = st.sidebar.checkbox("Afficher les bâtiments de fond / Show buildings", value=True, help="Décochez cette case pour rendre les cartes extrêmement rapides si vos fichiers contiennent des milliers de points.")
        if show_bld_on_map:
            max_bld_display = st.sidebar.slider(
                "Max bâtiments de fond à afficher",
                min_value=100,
                max_value=5000,
                value=1000,
                step=100,
                help="Limite le nombre de points affichés en arrière-plan pour maintenir la fluidité de la carte."
            )
        else:
            max_bld_display = 0

        # Target Output Folder Config
        st.sidebar.subheader("💾 Options d'enregistrement")
        output_folder_path = st.sidebar.text_input(
            texts['out_path_lbl'],
            value="./outputs"
        )
        
        # Section À Propos & Assistance dans la barre latérale
        st.sidebar.write("---")
        with st.sidebar.expander("ℹ️ À propos & Assistance / Help & Support", expanded=False):
            st.markdown("""
            **Outil d'Échantillonnage Spatial des Ménages**
            
            * **Conception** : Pratisig Consulting Services
            * **Assistance & Support** : Youssoupha Mbodji
            * **Email** : [pratisig.consulting@gmail.com](mailto:pratisig.consulting@gmail.com)
            
            *Développé pour appuyer les équipes d'épidémiologie et de santé publique sur le terrain sans dépendances ArcGIS.*
            """)
            
        # Run Calculation Trigger
        run_sampling = st.sidebar.button(
            texts['run_btn'],
            use_container_width=True,
            type="primary"
        )
        
        if run_sampling or 'last_results' in st.session_state:
            # Check if calculation needs to be run
            if run_sampling:
                with st.spinner("Traitement spatial en cours... / Processing spatial data..."):
                    # 1. Determine optimal metric projection
                    utm_epsg = get_utm_epsg(villages_df)
                    
                    # 2. Delineate Catchment Areas
                    catchments_utm = create_catchment_polygons(
                        villages_df,
                        search_radius_m,
                        name_field,
                        utm_epsg
                    )
                    
                    # 3. Project buildings to UTM
                    buildings_utm = buildings_df.to_crs(epsg=utm_epsg)
                    
                    # 4. Spatial Join to associate each building with its corresponding village catchment
                    # SECURITE : si la couche des batiments contient DEJA une colonne
                    # portant le meme nom que `name_field` (ex: "name"), gpd.sjoin la
                    # renomme en "name_left"/"name_right" puis le rename ci-dessous
                    # créerait des doublons -> KeyError au groupby. On gère donc les
                    # noms de colonnes explicitement :
                    #   - on renomme la colonne du BATIMENT en "_bld_<name_field>"
                    #     (elle est conservée, sans conflit) ;
                    #   - on renomme la colonne du VILLAGE en un nom temporaire unique
                    #     avant le join, puis on la restaure en `name_field` (la clé
                    #     de regroupement).
                    tmp_vil_name = "_vil_name_join_tmp"

                    buildings_for_join = buildings_utm.copy()
                    if name_field in buildings_for_join.columns:
                        buildings_for_join = buildings_for_join.rename(
                            columns={name_field: "_bld_" + str(name_field)}
                        )

                    catchments_for_join = catchments_utm[[name_field, 'geometry']].rename(
                        columns={name_field: tmp_vil_name}
                    )

                    bld_with_village_utm = gpd.sjoin(
                        buildings_for_join,
                        catchments_for_join,
                        how="inner",
                        predicate="intersects"
                    )

                    # Restaurer le nom de colonne attendu par la suite du code
                    # (en supprimant un éventuel doublon résiduel par sécurité).
                    if tmp_vil_name in bld_with_village_utm.columns:
                        if name_field in bld_with_village_utm.columns:
                            bld_with_village_utm = bld_with_village_utm.drop(columns=[name_field])
                        bld_with_village_utm = bld_with_village_utm.rename(
                            columns={tmp_vil_name: name_field}
                        )

                    # Remove spatial join index columns to avoid confusion
                    if 'index_right' in bld_with_village_utm.columns:
                        bld_with_village_utm = bld_with_village_utm.drop(columns='index_right')
                        
                    # Calculate buildings per village
                    building_counts = bld_with_village_utm.groupby(name_field).size().to_dict()
                    
                    # 5. Determine Sample Sizes per Village
                    village_targets = {}
                    all_villages = list(catchments_utm[name_field].unique())
                    
                    if sampling_method == texts['fixed_method']:
                        for v in all_villages:
                            village_targets[v] = int(sample_val)
                    elif sampling_method == texts['percent_method']:
                        for v in all_villages:
                            n_bld = building_counts.get(v, 0)
                            village_targets[v] = max(1, int(round(n_bld * sample_val / 100.0)))
                    elif sampling_method == texts['custom_method']:
                        # Taille propre à chaque grappe (tableau personnalisé).
                        # 0 = grappe exclue du tirage ; toute valeur > N sera
                        # plafonnée à N par l'algorithme (tous les bâtiments).
                        for v in all_villages:
                            village_targets[v] = int(custom_targets.get(
                                str(v), custom_default_n))
                    else: # Proportional Allocation
                        total_buildings_in_catchments = sum(building_counts.values())
                        if total_buildings_in_catchments > 0:
                            for v in all_villages:
                                n_bld = building_counts.get(v, 0)
                                proportional_val = sample_val * (n_bld / total_buildings_in_catchments)
                                village_targets[v] = max(1, int(round(proportional_val)))
                        else:
                            for v in all_villages:
                                village_targets[v] = 1
                                
                    # 6. Perform Spatial Constrained Sampling
                    sampled_subsets = []
                    village_sampling_details = []
                    
                    for v_name, group in bld_with_village_utm.groupby(name_field):
                        target_size = village_targets.get(
                            v_name, village_targets.get(str(v_name), 10))
                        n_avail = len(group)
                        
                        sampled_group = sample_village_buildings(
                            group,
                            target_size,
                            min_dist_m,
                            name_field,
                            relax_constraint
                        )
                        
                        if len(sampled_group) > 0:
                            sampled_subsets.append(sampled_group)
                            final_dist = sampled_group['actual_dist_constraint'].iloc[0]
                            status = sampled_group['sampling_status'].iloc[0]
                            n_sampled = len(sampled_group)
                        else:
                            final_dist = 0.0
                            status = ('Excluded (custom n=0)' if int(target_size) <= 0
                                      else 'No Buildings Sampled')
                            n_sampled = 0
                            
                        village_sampling_details.append({
                            'Village': v_name,
                            'Available Buildings': n_avail,
                            'Target': target_size,
                            'Sampled': n_sampled,
                            'Final Distance (m)': final_dist,
                            'Status': status
                        })
                        
                    # Handle villages with 0 buildings inside catchment
                    for v_name in all_villages:
                        if v_name not in building_counts:
                            st.warning(texts['no_bld_in_vil'].format(vil=v_name))
                            village_sampling_details.append({
                                'Village': v_name,
                                'Available Buildings': 0,
                                'Target': village_targets.get(v_name, 10),
                                'Sampled': 0,
                                'Final Distance (m)': 0.0,
                                'Status': '0 buildings in area'
                            })
                            
                    # Combine all sampled subsets
                    if sampled_subsets:
                        sampled_all_utm = gpd.GeoDataFrame(
                            pd.concat(sampled_subsets, ignore_index=True),
                            crs=f"EPSG:{utm_epsg}"
                        )
                        
                        # Project back to WGS84 for display and GPX/KML
                        sampled_all_wgs84 = sampled_all_utm.to_crs(epsg=4326)
                        catchments_wgs84 = catchments_utm.to_crs(epsg=4326)
                        
                        # Prepare attributes for final Shapefile / GeoJSON export (truncation protection)
                        export_gdf = gpd.GeoDataFrame(sampled_all_wgs84.copy())
                        export_gdf['lat'] = export_gdf.geometry.y
                        export_gdf['lon'] = export_gdf.geometry.x
                        
                        # Standardize columns to under 10 chars
                        if name_field != 'vil_name':
                            export_gdf['vil_name'] = export_gdf[name_field].astype(str)
                        if 'actual_dist_constraint' in export_gdf.columns:
                            export_gdf['dist_m'] = export_gdf['actual_dist_constraint']
                            
                        # Unique point ID generator per village
                        point_ids = []
                        village_counts = {}
                        for idx, row in export_gdf.iterrows():
                            v_name = str(row[name_field])
                            safe_v = "".join([c if c.isalnum() else "_" for c in v_name])[:5].upper()
                            village_counts[v_name] = village_counts.get(v_name, 0) + 1
                            point_ids.append(f"{safe_v}_{village_counts[v_name]:02d}")
                        export_gdf['pt_id'] = point_ids
                        
                        # Filter to essential export fields
                        cols_to_keep = ['geometry', 'pt_id', 'vil_name', 'lat', 'lon', 'dist_m', 'sampling_status']
                        # Keep any short original attributes
                        for col in export_gdf.columns:
                            if col not in cols_to_keep and len(col) <= 10 and col != 'geometry':
                                cols_to_keep.append(col)
                        export_gdf = export_gdf[cols_to_keep]
                        
                        # Save to session state to prevent lost calculations on reruns
                        st.session_state.last_results = {
                            'sampled_wgs84': sampled_all_wgs84,
                            'catchments_wgs84': catchments_wgs84,
                            'export_gdf': export_gdf,
                            'village_details': pd.DataFrame(village_sampling_details),
                            'utm_epsg': utm_epsg,
                            'building_counts': building_counts
                        }
                    else:
                        st.error("❌ Aucun point n'a pu être échantillonné. Vérifiez vos contraintes de distance ou vos couches.")
                        return
            
            # Retrieve processed results from session state
            results = st.session_state.last_results
            sampled_all_wgs84 = results['sampled_wgs84']
            catchments_wgs84 = results['catchments_wgs84']
            export_gdf = results['export_gdf']
            vil_details_df = results['village_details']
            building_counts = results['building_counts']
            
            # Calculate summary metrics
            tot_villages = len(vil_details_df)
            tot_bld = sum(building_counts.values())
            tot_sampled = len(export_gdf)
            achieved_targets = len(vil_details_df[vil_details_df['Status'] == 'Target Achieved'])
            success_rate = (achieved_targets / tot_villages) * 100 if tot_villages > 0 else 0
            
            # Calc actual average spacing
            avg_spacing = export_gdf['dist_m'].mean() if 'dist_m' in export_gdf.columns else min_dist_m

            # --- Qualité statistique de l'échantillon -------------------------
            # Calculée à chaque affichage (donc mise à jour après un
            # repositionnement manuel de point) à partir des derniers
            # paramètres de précision de la barre latérale.
            coords_by_village = {}
            try:
                export_utm_nn = export_gdf.to_crs(epsg=results.get('utm_epsg', 32628))
                for vil_nn, grp_nn in export_utm_nn.groupby('vil_name'):
                    coords_by_village[str(vil_nn)] = np.column_stack([
                        grp_nn.geometry.x.to_numpy(dtype=float),
                        grp_nn.geometry.y.to_numpy(dtype=float),
                    ])
            except Exception:
                coords_by_village = {}
            quality_per_cluster, quality_global, nn_values = sstats.compute_quality_stats(
                vil_details_df, coords_by_village,
                p_anticipated=stats_params['p_anticipated'],
                confidence=stats_params['confidence'],
                target_margin=stats_params['target_margin'],
            )

            # Write files to LOCAL directory (as requested)
            os.makedirs(output_folder_path, exist_ok=True)
            
            # Save Shapefile folder
            shp_folder = os.path.join(output_folder_path, "shapefile")
            os.makedirs(shp_folder, exist_ok=True)
            shp_out_path = os.path.join(shp_folder, "echantillon_spatial.shp")
            # Convert object columns to str to satisfy fiona
            gdf_shp = export_gdf.copy()
            for col in gdf_shp.columns:
                if col != 'geometry' and gdf_shp[col].dtype == 'object':
                    gdf_shp[col] = gdf_shp[col].astype(str)
            gdf_shp.to_file(shp_out_path, driver="ESRI Shapefile", engine="pyogrio")
            
            # Save GeoJSON
            geojson_folder = os.path.join(output_folder_path, "geojson")
            os.makedirs(geojson_folder, exist_ok=True)
            export_gdf.to_file(os.path.join(geojson_folder, "echantillon_spatial.geojson"), driver="GeoJSON", engine="pyogrio")
            
            # Save GPX and KML folders
            save_gpx_by_village(export_gdf, 'vil_name', output_folder_path)
            save_kml_by_village(export_gdf, 'vil_name', output_folder_path)
            
            # Save Excel List (+ feuille qualité statistique)
            excel_path = os.path.join(output_folder_path, "coordonnees_echantillon.xlsx")
            excel_df = pd.DataFrame(export_gdf.drop(columns='geometry'))
            with pd.ExcelWriter(excel_path, engine='openpyxl') as writer:
                excel_df.to_excel(writer, index=False, sheet_name="Echantillon")
                if not quality_per_cluster.empty:
                    quality_per_cluster.to_excel(
                        writer, index=False, sheet_name="Qualite_echantillon")

            # Save quality statistics CSV (par grappe)
            if not quality_per_cluster.empty:
                quality_per_cluster.to_csv(
                    os.path.join(output_folder_path, "statistiques_qualite.csv"),
                    index=False, sep=";", encoding="utf-8-sig",
                    decimal="," if lang == 'fr' else ".")
            
            # Save HTML Report
            summary_stats = {
                'villages': tot_villages,
                'buildings': tot_bld,
                'sampled': tot_sampled,
                'success_rate': success_rate,
                'label_vil': texts['metric_villages'],
                'label_bld': texts['metric_buildings'],
                'label_sampled': texts['metric_sampled'],
                'label_success': texts['metric_success'],
                'table_header_vil': texts['table_vil'],
                'table_header_bld': texts['table_bld'],
                'table_header_target': texts['table_target'],
                'table_header_sampled': texts['table_sampled'],
                'table_header_dist': texts['table_dist'],
                'table_header_status': texts['table_status']
            }
            html_content = generate_html_report(
                summary_stats, vil_details_df, lang,
                quality_per_cluster=quality_per_cluster,
                quality_global=quality_global, stats_params=stats_params)
            report_path = os.path.join(output_folder_path, "rapport_echantillonnage.html")
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
                
            # Local Save Confirmation Alert
            st.sidebar.success(f"{texts['save_success']} `{os.path.abspath(output_folder_path)}`")
            
            # Summary Metrics Display Row
            st.subheader(texts['summary_hdr'])
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                st.metric(texts['metric_villages'], f"{tot_villages}")
            with col2:
                st.metric(texts['metric_buildings'], f"{tot_bld:,}")
            with col3:
                st.metric(texts['metric_sampled'], f"{tot_sampled}")
            with col4:
                st.metric(texts['metric_success'], f"{success_rate:.1f}%")
            with col5:
                st.metric(texts['metric_avg_dist'], f"{avg_spacing:.1f} m")
                    
            # Split Layout: Left for Details Table, Right for Map
            left_col, right_col = st.columns([2, 3])
            
            with left_col:
                st.subheader(f"📋 {texts['sampling_details']}")
                st.dataframe(
                    vil_details_df.style.map(
                        lambda val: "background-color: #d4efdf; color: #196f3d;" if "Achieved" in str(val) or "Selected" in str(val) else "background-color: #fcf3cf; color: #7d6608;",
                        subset=['Status']
                    ),
                    use_container_width=True,
                    hide_index=True
                )
                
                # Download ZIP Button for Browser Users
                st.subheader(texts['download_hdr'])
                zip_bytes = create_results_zip(
                    export_gdf,
                    'vil_name',
                    output_folder_path,
                    summary_stats,
                    vil_details_df,
                    lang,
                    quality_per_cluster=quality_per_cluster,
                    quality_global=quality_global,
                    stats_params=stats_params
                )
                st.download_button(
                    label=f"📥 {texts['download_btn']}",
                    data=zip_bytes,
                    file_name="echantillon_spatial_complet.zip",
                    mime="application/zip",
                    use_container_width=True
                )
                
            with right_col:
                st.subheader(texts['map_title'])
                st.caption(texts['map_help'])
                
                # Calculate geographical center of selected households
                center_lat = export_gdf['lat'].mean()
                center_lon = export_gdf['lon'].mean()
                
                # Initialize Folium Map (or load from session state to persist zoom/pan)
                if 'map_center' not in st.session_state:
                    st.session_state['map_center'] = [center_lat, center_lon]
                if 'map_zoom' not in st.session_state:
                    st.session_state['map_zoom'] = 12
                    
                m = folium.Map(location=st.session_state['map_center'], zoom_start=st.session_state['map_zoom'])
                
                # Add Alternative Tile Layers (Basemaps)
                folium.TileLayer(
                    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                    attr="Esri World Imagery (Satellite)",
                    name="Image Satellite (Esri Sat)",
                    overlay=False
                ).add_to(m)
                
                folium.TileLayer(
                    tiles="OpenStreetMap",
                    name="Plan de Ville (OSM)",
                    overlay=False
                ).add_to(m)
                
                # Add Catchment Areas Layer
                catchments_layer = folium.FeatureGroup(name="Zones d'Influence (Catchments)", show=True)
                colors = ['#16a085', '#2980b9', '#8e44ad', '#d35400', '#c0392b', '#27ae60']
                
                for idx, row in catchments_wgs84.iterrows():
                    v_name = row[name_field]
                    color = colors[idx % len(colors)]
                    
                    # Highlight boundary style
                    style_fn = lambda x, col=color: {
                        'fillColor': col,
                        'color': col,
                        'fillOpacity': 0.18,
                        'weight': 2.5,
                        'dashArray': '4, 4'
                    }
                    
                    folium.GeoJson(
                        row.geometry,
                        style_function=style_fn,
                        tooltip=f"Village : {v_name}"
                    ).add_to(catchments_layer)
                catchments_layer.add_to(m)
                
                # Add All Buildings Layer (Clustered or circle markers for speed)
                bld_layer = folium.FeatureGroup(name="Tous les Bâtiments", show=False)
                marker_cluster = MarkerCluster(options={'maxClusterRadius': 40}).add_to(bld_layer)
                
                # Optimisation de la performance en fonction des choix utilisateur
                if show_bld_on_map and max_bld_display > 0:
                    buildings_wgs84 = buildings_df.to_crs(epsg=4326)
                    display_bld = buildings_wgs84.sample(min(max_bld_display, len(buildings_wgs84)))
                    
                    for _, row in display_bld.iterrows():
                        p = row.geometry
                        folium.CircleMarker(
                            location=[p.y, p.x],
                            radius=2,
                            color="#7f8c8d",
                            fill=True,
                            fill_color="#7f8c8d",
                            fill_opacity=0.6,
                            popup="Bâtiment"
                        ).add_to(marker_cluster)
                bld_layer.add_to(m)
                
                # Add Sampled Households (Red custom pins)
                sampled_layer = folium.FeatureGroup(name="Ménages Échantillonnés (Grappes)", show=True)
                for _, row in export_gdf.iterrows():
                    p = row.geometry
                    folium.Marker(
                        location=[p.y, p.x],
                        popup=folium.Popup(f"""
                        <div style='font-family: Arial, sans-serif; font-size: 13px; line-height: 1.4;'>
                            <b style='color: #1a5276; font-size: 14px;'>📍 {row['pt_id']}</b><br>
                            <b>Village :</b> {row['vil_name']}<br>
                            <b>Coordonnées :</b> {row['lat']:.6f}, {row['lon']:.6f}<br>
                            <b>Distance Spacing :</b> {row['dist_m']:.1f} m<br>
                            <span style='color: #27ae60; font-weight: bold;'>{row['sampling_status']}</span>
                        </div>
                        """, max_width=250),
                        icon=folium.Icon(color="red", icon="home", prefix="fa"),
                        tooltip=f"{row['pt_id']} ({row['vil_name']})"
                    ).add_to(sampled_layer)
                sampled_layer.add_to(m)
                
                # Add Controls
                folium.LayerControl(collapsed=False).add_to(m)
                
                # Ajout des outils de sélection et d'édition (Leaflet Draw) directement sur la carte !
                from folium.plugins import Draw
                draw_tool = Draw(
                    export=False,
                    position='topleft',
                    draw_options={
                        'polyline': False,
                        'polygon': False,
                        'circle': False,
                        'rectangle': False,
                        'circlemarker': False,
                        'marker': True # Permet de placer un nouveau point cible sur la carte
                    },
                    edit_options={
                        'edit': False,
                        'remove': True # Permet d'effacer les dessins
                    }
                )
                draw_tool.add_to(m)
                
                # Render Map in Streamlit
                # Gestion robuste de l'affichage de la carte sous forme d'exécutable compilé
                if getattr(sys, 'frozen', False):
                    from streamlit_folium import folium_static
                    folium_static(m, height=550)
                    st.info("💡 **Mode Exécutable Portable** : Pour déplacer un point de l'échantillon, saisissez ses coordonnées directement dans l'Option 2 de l'outil d'édition ci-dessous. En mode standard (script .bat), le clic direct sur la carte satellite est activé.")
                else:
                    # Rendu ultra-fluide avec conservation dynamique du centrage et du zoom !
                    map_data = st_folium(m, use_container_width=True, height=550, key="sampling_map", returned_objects=["last_clicked", "all_drawings"])
                    
# Zoom and center state is managed dynamically based on selection and click events
                    
                    # Initialisation sécurisée du mode de clic
                    if 'map_click_mode' not in st.session_state:
                        st.session_state['map_click_mode'] = 'select'
                    
                    # 1. Détecter si l'utilisateur a dessiné un point cible sur la carte avec l'outil de dessin Leaflet
                    if map_data and map_data.get('all_drawings'):
                        drawings = map_data['all_drawings']
                        if drawings:
                            last_drawing = drawings[-1]
                            if last_drawing.get('geometry') and last_drawing['geometry'].get('type') == 'Point':
                                draw_lon, draw_lat = last_drawing['geometry']['coordinates']
                                # Si cette coordonnée de dessin est différente de la dernière gérée, on l'applique
                                if st.session_state.get('last_handled_drawing_coords') != (draw_lat, draw_lon):
                                    st.session_state['last_handled_drawing_coords'] = (draw_lat, draw_lon)
                                    st.session_state['map_click'] = (draw_lat, draw_lon)
                                    st.session_state['map_center'] = [draw_lat, draw_lon]
                                    st.session_state['map_zoom'] = 18
                                    st.toast(f"🎯 Cible de repositionnement définie par l'outil de dessin sur la carte !", icon="🎯")
                                    st.rerun()
                    
                    # 2. Gestionnaire de clic unifié (Sélection et Repositionnement guidé par clic simple)
                    if map_data and map_data.get('last_clicked'):
                        click_coords = (map_data['last_clicked']['lat'], map_data['last_clicked']['lng'])
                        if st.session_state.get('last_handled_click') != click_coords:
                            st.session_state['last_handled_click'] = click_coords
                            
                            lat_clicked, lon_clicked = click_coords
                            
                            if st.session_state.get('map_click_mode') == 'select':
                                # Mode Sélection : Trouver le point le plus proche (rayon d'attraction de 250m)
                                dists_m = np.sqrt(
                                    ((export_gdf['lat'] - lat_clicked) * 111000)**2 + 
                                    ((export_gdf['lon'] - lon_clicked) * 111000 * np.cos(np.radians(lat_clicked)))**2
                                )
                                min_idx = dists_m.idxmin()
                                min_dist = dists_m[min_idx]
                                
                                if min_dist < 250.0:
                                    clicked_pt_id = export_gdf.loc[min_idx, 'pt_id']
                                    st.session_state['selected_pt_id'] = clicked_pt_id
                                    # Centrer automatiquement la carte sur le point sélectionné
                                    st.session_state['map_center'] = [lat_clicked, lon_clicked]
                                    st.session_state['map_zoom'] = 18
                                    # Basculer automatiquement en mode repositionnement !
                                    st.session_state['map_click_mode'] = 'move'
                                    st.toast(f"📍 Point `{clicked_pt_id}` sélectionné ! Vous pouvez cliquer sur la carte ou utiliser l'outil de dessin (icône repère) pour définir sa cible.", icon="📍")
                                    st.rerun()
                                else:
                                    st.toast("💡 Aucun point à proximité. Cliquez plus près d'un point rouge, ou utilisez la boîte de sélection ci-dessous.", icon="ℹ️")
                            else:
                                # Mode Repositionnement : Aucune contrainte de distance, définit la position exacte
                                st.session_state['map_click'] = click_coords
                                # Conserver le cadrage de carte sur la cible
                                st.session_state['map_center'] = [lat_clicked, lon_clicked]
                                st.session_state['map_zoom'] = 18
                                st.toast(f"🎯 Position cible définie pour `{st.session_state.get('selected_pt_id')}` !", icon="🎯")
                                st.rerun()
            
            # =================================================================
            # QUALITÉ STATISTIQUE DE L'ÉCHANTILLON (graphiques sous la carte)
            # =================================================================
            st.write("---")
            st.subheader(texts['quality_hdr'])
            _lbl_p = 'Proportion anticipée' if lang == 'fr' else 'Anticipated proportion'
            _lbl_conf = 'Niveau de confiance' if lang == 'fr' else 'Confidence level'
            _lbl_margin = "Marge d'erreur cible" if lang == 'fr' else 'Target margin of error'
            st.caption(
                f"{_lbl_p} p = {stats_params['p_anticipated_pct']} % · "
                f"{_lbl_conf} {stats_params['confidence_pct']} % · "
                f"{_lbl_margin} = {stats_params['target_margin_pct']} %"
            )

            def _fmt_stat(val, dec=1, suffix=" %"):
                if val is None or (isinstance(val, float) and pd.isna(val)):
                    return "—"
                txt = f"{float(val):.{dec}f}"
                if lang == 'fr':
                    txt = txt.replace(".", ",")
                return txt + suffix

            qg = quality_global or {}
            qm1, qm2, qm3, qm4, qm5 = st.columns(5)
            with qm1:
                st.metric(
                    f"{texts['metric_me_global']} ({stats_params['confidence_pct']} %)",
                    _fmt_stat(qg.get('ME_globale_%')),
                    delta=(f"n {'requis' if lang=='fr' else 'required'} : "
                           f"{qg.get('n_requis_total', '—')}"))
            with qm2:
                st.metric(texts['metric_fraction'],
                          _fmt_stat(qg.get('fraction_globale_%')))
            with qm3:
                st.metric(texts['metric_std_sizes'],
                          _fmt_stat(qg.get('taille_ecarttype'), dec=1, suffix=""),
                          delta=f"CV : {_fmt_stat(qg.get('taille_CV_%'))}")
            with qm4:
                st.metric(texts['metric_nn'],
                          _fmt_stat(qg.get('NN_ecarttype_m'), dec=1, suffix=" m"),
                          delta=f"{'Moy.' if lang=='fr' else 'Mean'} : "
                                f"{_fmt_stat(qg.get('NN_moy_m'), dec=1, suffix=' m')}")
            with qm5:
                st.metric(texts['metric_precision_ok'],
                          _fmt_stat(qg.get('pct_marge_cible_ok')))

            # Alerte : grappes dont la marge attendue dépasse la cible
            if not quality_per_cluster.empty:
                hors_cible = quality_per_cluster[
                    (quality_per_cluster['N_dispo'] > 0)
                    & (~quality_per_cluster['marge_cible_ok'].fillna(False))
                    & (quality_per_cluster['ME_%'].notna())
                ]
                if not hors_cible.empty:
                    noms_hc = ", ".join(
                        f"{row_q['Village']} (ME {_fmt_stat(row_q['ME_%'])}, "
                        f"n {'requis' if lang=='fr' else 'required'} "
                        f"{int(row_q['n_requis'])})"
                        for _, row_q in hors_cible.iterrows())
                    st.warning(
                        ("⚠️ Grappes au-dessus de la marge cible "
                         f"({stats_params['target_margin_pct']} %) — augmenter leur "
                         "taille (méthode « Personnalisé par grappe ») : "
                         if lang == 'fr' else
                         f"⚠️ Clusters above the target margin "
                         f"({stats_params['target_margin_pct']}%) — increase their "
                         "size (\"Custom per cluster\" method): ") + noms_hc)
                else:
                    st.success(
                        "✅ Toutes les grappes respectent la marge d'erreur cible "
                        f"({stats_params['target_margin_pct']} %)." if lang == 'fr' else
                        f"✅ All clusters meet the target margin of error "
                        f"({stats_params['target_margin_pct']}%).")

            with st.expander(texts['quality_note_title'], expanded=False):
                if lang == 'fr':
                    st.markdown(f"""
**Marge d'erreur attendue (par grappe)** — avant l'enquête, on ne connaît pas encore
la proportion qui sera observée sur le terrain. On calcule donc la précision qu'aurait
l'estimation d'une proportion anticipée **p = {stats_params['p_anticipated_pct']} %**
(50 % = pire cas, variance maximale) : `ME = z · √( p(1−p)/n · (N−n)/(N−1) )`,
avec correction pour population finie. Barre **rouge** sur le graphique = grappe
au-dessus de la marge cible ({stats_params['target_margin_pct']} %) : il faut y
échantillonner davantage de ménages (méthode « Personnalisé par grappe »).

**Taille requise (n requis)** — formule de Cochran : `n₀ = z²·p(1−p)/e²`, corrigée par
`n = n₀ / (1 + (n₀−1)/N)`. C'est le minimum pour atteindre la marge cible dans la grappe.

**Écart-type des tailles de grappes** — dispersion des `n` entre grappes (et son CV) :
un écart-type/CV élevé signale des grappes très inégalement échantillonnées
(pondérations très différentes lors de l'analyse).

**Distances au plus proche voisin (NN)** — pour chaque point échantillonné, distance
au point échantillonné le plus proche dans la même grappe : moyenne ± écart-type
donnent la régularité de la couverture spatiale (graphe de droite en bas). Un
écart-type élevé = couverture très irrégulière (zones denses / zones vides).

*\* La « marge globale » traite l'ensemble comme un tirage aléatoire simple sur le
total : c'est un ordre de grandeur. Après la collecte, recalculez l'erreur standard
avec la proportion réellement observée et l'effet de plan (DEFF, corrélation
intra-grappe) du plan en grappes.*
""")
                else:
                    st.markdown(f"""
**Expected margin of error (per cluster)** — before the survey, the proportion to be
observed in the field is not yet known. We therefore compute the precision of the
estimate for an anticipated proportion **p = {stats_params['p_anticipated_pct']}%**
(50% = worst case, maximum variance): `ME = z · √( p(1−p)/n · (N−n)/(N−1) )`,
with finite population correction. A **red** bar means the cluster exceeds the
target margin ({stats_params['target_margin_pct']}%) — sample more households there
("Custom per cluster" method).

**Required size (n required)** — Cochran's formula: `n₀ = z²·p(1−p)/e²`, corrected by
`n = n₀ / (1 + (n₀−1)/N)`. Minimum size to meet the target margin in that cluster.

**Standard deviation of cluster sizes** — dispersion of `n` across clusters (and its
CV): a high std. dev./CV means very unequal cluster sample sizes (very different
weights at analysis time).

**Nearest-neighbour distances (NN)** — for each sampled point, distance to the nearest
sampled point in the same cluster: mean ± std. dev. describe spatial coverage
regularity (bottom-right chart). A high std. dev. = very irregular coverage
(dense / empty areas).

*\* The "overall margin" treats the whole sample as a simple random sample of the
total: an order of magnitude only. After data collection, recompute the standard
error with the actually observed proportion and the cluster design effect (DEFF /
intra-cluster correlation).*
""")

            # --- Graphiques (2 × 2) sous la carte ---
            chart_col1, chart_col2 = st.columns(2)
            with chart_col1:
                _lbl_me_chart = ("Marge d'erreur attendue par grappe" if lang == 'fr'
                                 else 'Expected margin of error by cluster')
                st.markdown(f"**{_lbl_me_chart}**")
                st.markdown(
                    sstats.svg_margin_of_error_chart(
                        quality_per_cluster,
                        target_margin_pct=float(stats_params['target_margin_pct']),
                        confidence_pct=float(stats_params['confidence_pct']),
                        lang=lang),
                    unsafe_allow_html=True)
            with chart_col2:
                st.markdown(
                    f"**{'Taille cible vs obtenue par grappe' if lang=='fr' else 'Target vs achieved size by cluster'}**")
                st.markdown(
                    sstats.svg_target_vs_sampled_chart(quality_per_cluster, lang=lang),
                    unsafe_allow_html=True)

            chart_col3, chart_col4 = st.columns(2)
            with chart_col3:
                _lbl_frac_chart = ("Fraction d'échantillonnage (n/N) par grappe" if lang == 'fr'
                                   else 'Sampling fraction (n/N) by cluster')
                st.markdown(f"**{_lbl_frac_chart}**")
                st.markdown(
                    sstats.svg_sampling_fraction_chart(
                        quality_per_cluster,
                        global_fraction_pct=float(qg.get('fraction_globale_%'))
                        if qg.get('fraction_globale_%') is not None else None,
                        lang=lang),
                    unsafe_allow_html=True)
            with chart_col4:
                st.markdown(
                    f"**{'Distances au plus proche voisin entre points échantillonnés' if lang=='fr' else 'Nearest-neighbour distances between sampled points'}**")
                st.markdown(
                    sstats.svg_nn_histogram_chart(nn_values, lang=lang),
                    unsafe_allow_html=True)

            # --- Tableau de qualité détaillé ---
            if not quality_per_cluster.empty:
                st.markdown(
                    f"#### {'Indicateurs de qualité par grappe' if lang=='fr' else 'Quality indicators by cluster'}")
                st.dataframe(quality_per_cluster, use_container_width=True, hide_index=True)
                st.download_button(
                    label=("📥 Télécharger les statistiques de qualité (CSV)"
                           if lang == 'fr' else
                           "📥 Download quality statistics (CSV)"),
                    data=quality_per_cluster.to_csv(
                        index=False, sep=";",
                        decimal="," if lang == 'fr' else ".").encode("utf-8-sig"),
                    file_name="statistiques_qualite.csv",
                    mime="text/csv",
                    key="dl_quality_csv",
                )

                        # Outil d'Édition et de Repositionnement Manuel
            st.write("---")
            with st.expander("✍️ Outil d'Édition : Repositionnement Manuel des Points / Point Repositioning Tool", expanded=False):
                st.markdown("""
                **Cet outil vous permet d'ajuster manuellement la position des points échantillonnés si certains ne tombent pas sur de vrais toits de bâtiments (visibles sur l'imagerie satellite d'Esri).**
                
                **Instructions :**
                1. Sélectionnez dans le menu déroulant ci-dessous le point que vous souhaitez déplacer (ex: `YOFF_01`).
                2. Cliquez n'importe où sur la carte satellite ci-dessus à l'endroit exact où vous souhaitez placer ce point.
                3. Les coordonnées cliquées s'afficheront ci-dessous. Cliquez sur le bouton vert **"Déplacer le point ici"** pour appliquer le déplacement.
                """)
                
                # Sélecteur de mode de clic interactif et visuel
                if 'map_click_mode' not in st.session_state:
                    st.session_state['map_click_mode'] = 'select'
                
                st.write("👉 **Mode d'interaction actuel sur la carte :**")
                click_mode = st.radio(
                    "Mode d'interaction",
                    options=["Selection", "Deplacement"],
                    format_func=lambda x: "📍 Sélectionner un point (cliquez près d'un point rouge sur la carte)" if x == "Selection" else "🎯 Définir la position cible (cliquez sur le toit réel du bâtiment)",
                    index=0 if st.session_state['map_click_mode'] == 'select' else 1,
                    horizontal=True,
                    label_visibility="collapsed"
                )
                mapped_mode = 'select' if click_mode == "Selection" else 'move'
                if mapped_mode != st.session_state['map_click_mode']:
                    st.session_state['map_click_mode'] = mapped_mode
                    st.rerun()
                
                pt_ids = list(export_gdf['pt_id'].unique())
                
                # Initialiser selected_pt_id dans l'état de session si manquant
                if 'selected_pt_id' not in st.session_state or st.session_state['selected_pt_id'] not in pt_ids:
                    st.session_state['selected_pt_id'] = pt_ids[0] if pt_ids else None
                    
                # Déterminer l'index correspondant
                default_idx = pt_ids.index(st.session_state['selected_pt_id']) if st.session_state['selected_pt_id'] in pt_ids else 0
                
                selected_pt = st.selectbox(
                    "Sélectionnez le point à déplacer / Select point to move", 
                    options=pt_ids,
                    index=default_idx
                )
                
                # Mettre à jour l'état de session en cas de changement manuel de la boîte de sélection (et centrer la carte au zoom 18)
                if selected_pt != st.session_state['selected_pt_id']:
                    st.session_state['selected_pt_id'] = selected_pt
                    pt_row = export_gdf[export_gdf['pt_id'] == selected_pt].iloc[0]
                    st.session_state['map_center'] = [pt_row['lat'], pt_row['lon']]
                    st.session_state['map_zoom'] = 18
                    st.session_state['map_click_mode'] = 'move' # Basculer directement en mode repositionnement !
                    st.rerun()
                
                # Find current row
                pt_row = export_gdf[export_gdf['pt_id'] == selected_pt].iloc[0]
                current_lat = pt_row['lat']
                current_lon = pt_row['lon']
                
                st.write(f"📍 **Position actuelle de `{selected_pt}`** : Latitude `{current_lat:.6f}` | Longitude `{current_lon:.6f}`")
                
                col_edit1, col_edit2 = st.columns(2)
                
                with col_edit1:
                    st.markdown("#### Option 1 : Repositionner par clic sur la carte")
                    if 'map_click' in st.session_state and st.session_state['map_click'] is not None:
                        clicked_lat, clicked_lon = st.session_state['map_click']
                        st.success(f"🎯 **Coordonnées cliquées sur la carte** : Latitude `{clicked_lat:.6f}` | Longitude `{clicked_lon:.6f}`")
                        
                        if st.button(f"👉 Déplacer `{selected_pt}` ici", type="primary", key="btn_move_click"):
                            idx_to_update = export_gdf[export_gdf['pt_id'] == selected_pt].index[0]
                            
                            # Update export_gdf
                            export_gdf.at[idx_to_update, 'geometry'] = Point(clicked_lon, clicked_lat)
                            export_gdf.at[idx_to_update, 'lat'] = clicked_lat
                            export_gdf.at[idx_to_update, 'lon'] = clicked_lon
                            export_gdf.at[idx_to_update, 'sampling_status'] = 'Repositionné manuellement / Manually repositioned'
                            
                            # Update sampled_wgs84
                            sampled_all_wgs84.at[idx_to_update, 'geometry'] = Point(clicked_lon, clicked_lat)
                            
                            # Save back to session state
                            st.session_state.last_results['export_gdf'] = export_gdf
                            st.session_state.last_results['sampled_wgs84'] = sampled_all_wgs84
                            
                            st.toast(f"Point {selected_pt} déplacé avec succès !", icon="✅")
                            # Centrer la carte sur la nouvelle position et repasser en mode Sélection
                            st.session_state['map_center'] = [clicked_lat, clicked_lon]
                            st.session_state['map_zoom'] = 18
                            st.session_state['map_click_mode'] = 'select'
                            # Clear map click
                            st.session_state['map_click'] = None
                            st.rerun()
                    else:
                        st.info("💡 Cliquez n'importe où sur la carte ci-dessus pour sélectionner un nouvel emplacement pour ce point.")
                        
                with col_edit2:
                    st.markdown("#### Option 2 : Repositionner par saisie manuelle")
                    manual_lat = st.number_input("Nouvelle Latitude", value=float(current_lat), format="%.6f", key="man_lat")
                    manual_lon = st.number_input("Nouvelle Longitude", value=float(current_lon), format="%.6f", key="man_lon")
                    
                    if st.button("💾 Enregistrer la saisie manuelle", key="btn_move_manual"):
                        idx_to_update = export_gdf[export_gdf['pt_id'] == selected_pt].index[0]
                        
                        # Update export_gdf
                        export_gdf.at[idx_to_update, 'geometry'] = Point(manual_lon, manual_lat)
                        export_gdf.at[idx_to_update, 'lat'] = manual_lat
                        export_gdf.at[idx_to_update, 'lon'] = manual_lon
                        export_gdf.at[idx_to_update, 'sampling_status'] = 'Repositionné manuellement / Manually repositioned'
                        
                        # Update sampled_wgs84
                        sampled_all_wgs84.at[idx_to_update, 'geometry'] = Point(manual_lon, manual_lat)
                        
                        st.session_state.last_results['export_gdf'] = export_gdf
                        st.session_state.last_results['sampled_wgs84'] = sampled_all_wgs84
                        
                        st.toast(f"Point {selected_pt} mis à jour !", icon="💾")
                        # Centrer la carte sur la position saisie et repasser en mode Sélection
                        st.session_state['map_center'] = [manual_lat, manual_lon]
                        st.session_state['map_zoom'] = 18
                        st.session_state['map_click_mode'] = 'select'
                        st.rerun()

            # Deployment & User Instructions at the Bottom
            st.write("---")
            instr_col1, instr_col2 = st.columns(2)
            with instr_col1:
                st.subheader(texts['osmand_guide'])
                st.markdown(texts['osmand_steps'])
            with instr_col2:
                st.subheader(texts['google_earth_guide'])
                st.markdown(texts['google_earth_steps'])
                
            # Bas de page officiel Pratisig
            st.write("---")
            st.markdown(
                "<div style='text-align: center; color: #7f8c8d; font-size: 0.9em; padding: 20px 10px 10px 10px;'>"
                "Conception : <b>Pratisig Consulting Services</b> &nbsp;•&nbsp; Assistance / Contact : "
                "<b>Youssoupha Mbodji</b> (<a href='mailto:pratisig.consulting@gmail.com'>pratisig.consulting@gmail.com</a>)"
                "</div>",
                unsafe_allow_html=True
            )
                
        else:
            # Preview map when data is loaded but sampling has not run yet
            left_p, right_p = st.columns([2, 3])
            
            with left_p:
                st.subheader("👉 Prêt pour l'échantillonnage !")
                st.markdown(f"""
                ### Données chargées avec succès :
                * **Couche des Villages / Localités** : `{len(villages_df)}` entités chargées.
                * **Couche des Bâtiments / Toîts** : `{len(buildings_df)}` points chargés.
                
                ---
                
                ### Instructions :
                1. **Vérifiez vos données** de départ sur la carte de droite. Les points de village et les bâtiments y sont représentés.
                2. **Sélectionnez le champ de nom** des villages dans la barre latérale gauche (sous "Attributs").
                3. **Réglez vos paramètres** (rayon de recherche, distance minimale de sécurité, méthode d'allocation).
                4. **Cliquez sur le bouton rouge 'Lancer l'Échantillonnage Spatial'** dans la barre latérale pour générer votre échantillon.
                """)
                
            with right_p:
                st.subheader("🗺️ Carte de Prévisualisation des Données Brutes")
                st.caption("Cette carte affiche la position réelle de vos villages et bâtiments d'origine pour vérifier leur superposition.")
                
                # Center map on villages centroid
                v_centroid = villages_df.geometry.union_all().centroid
                m_preview = folium.Map(location=[v_centroid.y, v_centroid.x], zoom_start=12)
                
                # Add Satellite and OSM
                folium.TileLayer(
                    tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
                    attr="Esri World Imagery (Satellite)",
                    name="Image Satellite (Esri Sat)",
                    overlay=False
                ).add_to(m_preview)
                
                folium.TileLayer(
                    tiles="OpenStreetMap",
                    name="Plan de Ville (OSM)",
                    overlay=False
                ).add_to(m_preview)
                
                # Show villages
                vil_layer = folium.FeatureGroup(name="Villages d'Origine", show=True)
                for idx, row in villages_df.iterrows():
                    p = row.geometry
                    if p is not None:
                        v_name = str(row[name_field]) if name_field in villages_df.columns else f"Village {idx+1}"
                        if p.geom_type == 'Point' and hasattr(p, 'y') and hasattr(p, 'x'):
                            folium.Marker(
                                location=[p.y, p.x],
                                tooltip=v_name,
                                icon=folium.Icon(color="blue", icon="info-sign")
                            ).add_to(vil_layer)
                    else: # Polygon
                        folium.GeoJson(
                            p,
                            tooltip=v_name,
                            style_function=lambda x: {'fillColor': '#3498db', 'color': '#2980b9', 'weight': 2, 'fillOpacity': 0.2}
                        ).add_to(vil_layer)
                vil_layer.add_to(m_preview)
                
                # Show buildings in a cluster for speed
                bld_layer = folium.FeatureGroup(name="Tous les Bâtiments", show=True)
                marker_cluster_preview = MarkerCluster(options={'maxClusterRadius': 45}).add_to(bld_layer)
                
                # Optimisation de la performance de prévisualisation (Sécurisée contre les géométries nulles)
                if show_bld_on_map and max_bld_display > 0:
                    display_bld_prev = buildings_df.sample(min(max_bld_display, len(buildings_df)))
                    for _, row in display_bld_prev.iterrows():
                        p = row.geometry
                        if p is not None and hasattr(p, 'y') and hasattr(p, 'x'):
                            folium.CircleMarker(
                                location=[p.y, p.x],
                                radius=2,
                                color="#7f8c8d",
                                fill=True,
                                fill_color="#7f8c8d",
                                fill_opacity=0.6,
                                popup="Bâtiment"
                            ).add_to(marker_cluster_preview)
                bld_layer.add_to(m_preview)
                
                folium.LayerControl(collapsed=False).add_to(m_preview)
                
                # Render preview map
                if getattr(sys, 'frozen', False):
                    from streamlit_folium import folium_static
                    folium_static(m_preview, height=500)
                else:
                    st_folium(m_preview, use_container_width=True, height=500, key="preview_map", returned_objects=[])

    else:
        # Prompt user to load datasets in sidebar
        st.warning(f"👈 {texts['sel_village_warning']}")
        
        # Display sample dashboard image or simulated map info as a placeholder
        st.info("💡 **Astuce / Tip** : Pour tester l'outil immédiatement sans données, cochez l'option **'Générer des données de simulation'** dans la barre latérale gauche !")

if __name__ == '__main__':
    main()
