# Mesh Pipeline

Pipeline Python pour l'export de meshes anatomiques depuis des volumes micro-CT vers des formats optimisés pour la VR (Meta Quest).

## Installation

```bash
# Créer l'environnement virtuel
python -m venv .venv
source .venv/bin/activate

# Installer le package
pip install -e .

# Ou avec les outils de dev
pip install -e ".[dev]"
```

Ou via Make:
```bash
make install      # Installation de base
make install-dev  # Avec outils de dev (black, ruff, pytest)
```

## Structure

```
mesh_pipeline/
├── src/mesh_pipeline/
│   ├── __init__.py
│   ├── config.py          # Chargement et validation YAML
│   ├── volume_loader.py   # Lecture volumes (MHA, NIfTI, TIFF)
│   ├── mesh_processing.py # Isosurface, décimation, lissage
│   ├── mesh_export.py     # Export OBJ, PLY
│   ├── export_meshes.py   # Script CLI principal
│   ├── qc_mesh.py         # Contrôle qualité
│   └── convert_glb.py     # Wrapper conversion GLB
├── scripts/
│   └── convert_to_glb.py  # Script Blender headless
├── configs/
│   └── rice_sample.yaml   # Config exemple
├── tests/
├── pyproject.toml
├── Makefile
└── README.md
```

## Usage

### 1. Créer une configuration

Copier et adapter `configs/rice_sample.yaml`:

```yaml
name: my_dataset

input:
  path: ../data/volumes/my_volume.mha
  type: volume

layers:
  - name: layer1
    iso_value: 100
    color: [0.8, 0.6, 0.4]

processing:
  decimation_target: 0.1
  smoothing: true

output:
  format: glb
```

### 2. Exporter les meshes

```bash
# Via Make
make export DATASET=my_dataset

# Ou directement
python -m mesh_pipeline.export_meshes \
    --config configs/my_dataset.yaml \
    --output ../data/meshes/my_dataset/

# Preview (stats sans export)
python -m mesh_pipeline.export_meshes \
    --config configs/my_dataset.yaml \
    --preview
```

### 3. Contrôle qualité

```bash
# Via Make
make qc DATASET=my_dataset

# Ou directement
python -m mesh_pipeline.qc_mesh \
    --input ../data/meshes/my_dataset/ \
    --report qc_report.csv
```

### 4. Conversion GLB (nécessite Blender)

```bash
# Fichier unique
python -m mesh_pipeline.convert_glb input.ply output.glb

# Dossier complet
python -m mesh_pipeline.convert_glb \
    --input ../data/meshes/my_dataset/ \
    --output ../data/meshes/my_dataset/glb/

# Combiner en un seul GLB
python -m mesh_pipeline.convert_glb \
    --input ../data/meshes/my_dataset/ \
    --output ../data/meshes/my_dataset/glb/ \
    --combine
```

## Formats supportés

### Entrée (volumes)
- `.mha`, `.mhd` - MetaImage
- `.nii`, `.nii.gz` - NIfTI
- `.tif`, `.tiff` - TIFF (stack ou multi-page)

### Entrée (meshes existants)
- `.obj` - Wavefront OBJ
- `.ply` - PLY
- `.stl` - STL

### Sortie
- `.obj` - Wavefront OBJ (intermédiaire)
- `.ply` - PLY avec couleurs (intermédiaire)
- `.glb` - glTF Binary (pour Unity/Quest)

## Configuration détaillée

### Section `input`

| Paramètre | Type | Description |
|-----------|------|-------------|
| `path` | string | Chemin vers le fichier (relatif ou absolu) |
| `type` | string | `volume` ou `mesh` |
| `voxel_size_mm` | [x,y,z] | Taille voxel si non dans métadonnées |

### Section `layers`

| Paramètre | Type | Description |
|-----------|------|-------------|
| `name` | string | Nom de la couche (utilisé pour fichiers) |
| `iso_value` | float | Valeur d'isosurface |
| `color` | [r,g,b] | Couleur RGB (0-1) |
| `opacity` | float | Opacité (0-1) |
| `decimation_target` | float | Override du ratio de décimation |
| `smoothing` | bool | Override du lissage |

### Section `processing`

| Paramètre | Type | Default | Description |
|-----------|------|---------|-------------|
| `decimation_target` | float | 0.1 | Ratio de triangles à conserver |
| `decimation_method` | string | "quadric" | "quadric" ou "decimate_pro" |
| `smoothing` | bool | true | Activer le lissage |
| `smoothing_iterations` | int | 20 | Nombre d'itérations |
| `smoothing_pass_band` | float | 0.1 | Fréquence de coupure |
| `clean_mesh` | bool | true | Nettoyer le mesh |
| `compute_normals` | bool | true | Recalculer les normales |
| `fill_holes` | bool | false | Remplir les trous |
| `largest_component_only` | bool | false | Garder seulement la plus grande |

### Section `output`

| Paramètre | Type | Default | Description |
|-----------|------|---------|-------------|
| `scale_mm` | float | 1.0 | Facteur d'échelle |
| `format` | string | "glb" | Format final |
| `export_intermediate` | bool | true | Exporter aussi OBJ/PLY |
| `lod_levels` | [float] | null | Niveaux de LOD |
| `combine_layers` | bool | false | Un seul GLB pour tout |
| `metadata_json` | bool | true | Générer rapport JSON |

## Budgets Quest

| Métrique | Recommandé | Maximum |
|----------|------------|---------|
| Triangles par mesh | < 500k | 1M |
| Triangles total | < 300k | 1M |
| Taille fichier | < 100 MB | 200 MB |
| Taille totale | < 500 MB | 1 GB |
| Draw calls | < 50 | 100 |

## Développement

```bash
# Formater le code
make format

# Linter
make lint

# Tests
make test

# Figer les dépendances
make freeze
```

## Dépendances

### Requises
- Python >= 3.10
- VTK >= 9.2.0
- NumPy >= 1.24.0
- PyYAML >= 6.0
- tqdm >= 4.65.0

### Pour conversion GLB
- Blender >= 4.0 (externe, pas Python)

### Optionnelles
- PyVista (visualisation debug)
- trimesh (inspection)
- scikit-image (pré-traitements)
