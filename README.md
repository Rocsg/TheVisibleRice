# Visible Rice VR - Pipeline de Visualisation Anatomique

Pipeline de visualisation immersive de structures anatomiques du riz issues d'imagerie X-ray (micro-CT / synchrotron), avec focus sur les réseaux d'aérenchymes.

## Objectifs

- Construire un pipeline robuste d'export de meshes scientifiques vers une application VR standalone (Meta Quest)
- Extraction offline de meshes optimisés à partir de volumes 3D
- Navigation immersive et exploration qualitative pour médiation scientifique
- Qualité géométrique et cohérence métrique prioritaires

## Architecture

```
visible_rice_v1/
├── mesh_pipeline/      # Python + VTK - export meshes
│   ├── src/            # Code source
│   ├── configs/        # Fichiers YAML de configuration
│   └── scripts/        # Scripts Blender, utilitaires
├── unity_viewer/       # Unity Quest - app Android VR
└── data/               # Volumes, meshes exportés, configs (LFS)
```

## Stack Technique

### Pipeline (offline)
- **Python 3.10+** avec environnement venv dédié
- **VTK** pour extraction isosurfaces, nettoyage, décimation
- **Blender** (CLI) pour conversion vers GLB
- Export: OBJ/PLY (intermédiaire) → GLB (embarqué)

### Viewer VR
- **Unity** (Android / Meta Quest)
- **URP** (Universal Render Pipeline)
- **OpenXR** + Meta XR SDK

## Installation

### Pipeline Python

```bash
cd mesh_pipeline
python -m venv .venv
source .venv/bin/activate  # Linux/macOS
pip install -U pip
pip install -e .
```

### Commandes rapides

```bash
make install        # Installe l'environnement Python
make export DATASET=rice_sample  # Exporte les meshes
make qc DATASET=rice_sample      # Contrôle qualité
make format         # Formate le code (black, isort)
make lint           # Vérifie le code (ruff)
```

## Versions Testées

| Composant | Version |
|-----------|---------|
| Python | 3.10+ |
| VTK | 9.3.x |
| Blender | 4.0+ |
| Unity | 2022.3 LTS |
| Meta XR SDK | 60+ |

## Usage

### 1. Préparer une config dataset

```yaml
# configs/rice_sample.yaml
input:
  path: ../data/volumes/rice_sample.mha
  type: volume  # ou 'mesh'

layers:
  - name: cortex
    iso_value: 120
    color: [0.8, 0.6, 0.4]
  - name: stele
    iso_value: 180
    color: [0.6, 0.4, 0.3]
  - name: aerenchyme
    iso_value: 80
    color: [0.9, 0.9, 0.8]

processing:
  decimation_target: 0.1  # ratio cible
  smoothing: true
  smoothing_iterations: 20

output:
  scale_mm: 1.0
  format: glb
```

### 2. Exporter les meshes

```bash
python -m mesh_pipeline.export_meshes \
    --config configs/rice_sample.yaml \
    --output ../data/meshes/rice_sample/
```

### 3. Contrôle qualité

```bash
python -m mesh_pipeline.qc_mesh \
    --input ../data/meshes/rice_sample/ \
    --report report.csv
```

## Contraintes de Performance (Quest)

| Métrique | Cible |
|----------|-------|
| Triangles totaux | 300k - 1M max |
| Taille GLB totale | < 500 MB |
| FPS | 72 stable |
| Draw calls | Limités (regrouper meshes) |

## Licence

Projet de recherche - Usage interne
