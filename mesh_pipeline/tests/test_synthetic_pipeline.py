#!/usr/bin/env python3
"""
Test du pipeline avec des données synthétiques.
Crée un volume 3D synthétique simulant des structures anatomiques de type riz,
puis exécute le pipeline complet d'export.
"""

import json
import sys
from pathlib import Path

import numpy as np

try:
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk
except ImportError:
    print("VTK non installé. Installation...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "vtk", "numpy", "pyyaml", "tqdm"])
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk


def create_synthetic_saturn_volume(
    size: tuple[int, int, int] = (200, 200, 200),
    spacing_mm: tuple[float, float, float] = (0.02, 0.02, 0.02),
) -> vtk.vtkImageData:
    """
    Crée un volume synthétique avec deux sphères connectées entourées de tores (style Saturne).
    
    Structure:
    - Deux sphères qui se touchent au centre - valeur ~200
    - Zone de connexion entre les deux - valeur ~180
    - Tores (anneaux épais) autour de chaque sphère - valeur ~150
    
    Args:
        size: Dimensions (x, y, z) en voxels
        spacing_mm: Taille des voxels en mm
    
    Returns:
        vtkImageData avec le volume synthétique
    """
    print(f"Création volume synthétique 'Double Saturne' {size}...")
    
    nx, ny, nz = size
    
    # Créer un array numpy en ordre (X, Y, Z) pour VTK
    # VTK utilise l'ordre column-major (Fortran), donc avec flatten(order='F')
    # un array (nx, ny, nz) sera linéarisé correctement pour VTK
    volume = np.zeros((nx, ny, nz), dtype=np.uint8)
    
    # Centre global
    cx, cy, cz = nx // 2, ny // 2, nz // 2
    
    # Créer une grille 3D de coordonnées en ordre (X, Y, Z)
    x = np.arange(nx)
    y = np.arange(ny)
    z = np.arange(nz)
    xx, yy, zz = np.meshgrid(x, y, z, indexing='ij')
    
    # === Paramètres des SPHÈRES (pas sphéroïdes) ===
    # Décalage des centres le long de Z
    offset_z = nz // 5  # Distance du centre global
    
    # Rayon des sphères (identique dans toutes les directions)
    radius = nx // 4  # Rayon unique pour des sphères parfaites
    
    # Centre sphère 1 (en haut)
    c1z = cz + offset_z
    # Centre sphère 2 (en bas)
    c2z = cz - offset_z
    
    # === Sphère 1 ===
    dist_sphere1 = np.sqrt((xx - cx)**2 + (yy - cy)**2 + (zz - c1z)**2)
    mask_sphere1 = dist_sphere1 <= radius
    volume[mask_sphere1] = 200
    
    # === Sphère 2 ===
    dist_sphere2 = np.sqrt((xx - cx)**2 + (yy - cy)**2 + (zz - c2z)**2)
    mask_sphere2 = dist_sphere2 <= radius
    volume[mask_sphere2] = 200
    
    # === Zone de connexion (pont entre les deux) ===
    # Cylindre vertical connectant les deux sphères
    r_connection = radius // 2  # Rayon du pont
    dist_from_axis = np.sqrt((xx - cx)**2 + (yy - cy)**2)
    z_between = (zz >= c2z) & (zz <= c1z)
    mask_connection = (dist_from_axis <= r_connection) & z_between
    volume[mask_connection] = 180  # Légèrement différent
    
    # === Tore 1 (anneau autour de la sphère 1) ===
    # Paramètres du tore: R = rayon majeur (du centre au centre du tube)
    #                     r = rayon mineur (rayon du tube)
    R1 = radius + 10  # Rayon majeur (un peu plus grand que la sphère)
    r1 = 8            # Rayon du tube (épaisseur de l'anneau)
    
    # Distance au cercle central du tore (dans le plan XY à z=c1z)
    dist_to_ring1 = np.sqrt((xx - cx)**2 + (yy - cy)**2)
    dist_to_torus1 = np.sqrt((dist_to_ring1 - R1)**2 + (zz - c1z)**2)
    mask_torus1 = dist_to_torus1 <= r1
    volume[mask_torus1] = 150
    
    # === Tore 2 (anneau autour de la sphère 2) ===
    R2 = radius + 10
    r2 = 8
    
    dist_to_ring2 = np.sqrt((xx - cx)**2 + (yy - cy)**2)
    dist_to_torus2 = np.sqrt((dist_to_ring2 - R2)**2 + (zz - c2z)**2)
    mask_torus2 = dist_to_torus2 <= r2
    volume[mask_torus2] = 150
    
    # === Optionnel: Deuxième anneau incliné sur la sphère 1 ===
    # Rotation de 45° autour de l'axe X
    angle = np.pi / 4
    # Coordonnées tournées
    yy_rot = (yy - cy) * np.cos(angle) - (zz - c1z) * np.sin(angle)
    zz_rot = (yy - cy) * np.sin(angle) + (zz - c1z) * np.cos(angle)
    
    R3 = radius + 15
    r3 = 6
    dist_to_ring3 = np.sqrt((xx - cx)**2 + yy_rot**2)
    dist_to_torus3 = np.sqrt((dist_to_ring3 - R3)**2 + zz_rot**2)
    mask_torus3 = dist_to_torus3 <= r3
    volume[mask_torus3] = 140
    
    # Note: On n'ajoute PAS de bruit car ça crée des trous dans les isosurfaces
    # Le bruit gaussien σ=3 faisait passer certains voxels sous le seuil d'isosurface,
    # créant des milliers de composantes déconnectées.
    # Pour simuler du bruit réaliste de micro-CT, il faudrait:
    # 1. Ajouter le bruit AVANT l'isosurface mais avec un seuil plus bas
    # 2. Ou appliquer un filtre de lissage gaussien sur le volume
    
    # Convertir en vtkImageData
    image_data = vtk.vtkImageData()
    image_data.SetDimensions(nx, ny, nz)
    image_data.SetSpacing(spacing_mm[0], spacing_mm[1], spacing_mm[2])
    image_data.SetOrigin(0, 0, 0)
    
    # VTK utilise l'ordre Fortran (column-major): flatten avec order="F"
    vtk_array = numpy_to_vtk(volume.flatten(order="F"), deep=True, array_type=vtk.VTK_UNSIGNED_CHAR)
    image_data.GetPointData().SetScalars(vtk_array)
    
    print(f"  Dimensions: {image_data.GetDimensions()}")
    print(f"  Spacing: {image_data.GetSpacing()} mm")
    print(f"  Scalar range: {image_data.GetScalarRange()}")
    print(f"  Structures: 2 sphères + pont + 3 tores")
    
    return image_data


def save_volume_mha(image_data: vtk.vtkImageData, path: Path):
    """Sauvegarde un volume en format MHA."""
    writer = vtk.vtkMetaImageWriter()
    writer.SetFileName(str(path))
    writer.SetInputData(image_data)
    writer.Write()
    print(f"Volume sauvegardé: {path}")


def run_pipeline_test():
    """Exécute le test complet du pipeline."""
    
    print("=" * 60)
    print("TEST PIPELINE MESH - DONNÉES SYNTHÉTIQUES")
    print("=" * 60)
    
    # Chemins
    base_dir = Path(__file__).parent.parent
    data_dir = base_dir.parent / "data"
    volumes_dir = data_dir / "volumes"
    meshes_dir = data_dir / "meshes" / "synthetic_saturn"
    configs_dir = base_dir / "configs"
    
    # Créer les dossiers
    volumes_dir.mkdir(parents=True, exist_ok=True)
    meshes_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Créer le volume synthétique
    print("\n[1/5] Création du volume synthétique...")
    volume = create_synthetic_saturn_volume(
        size=(150, 150, 180),  # Taille adaptée pour les deux sphéroïdes
        spacing_mm=(0.02, 0.02, 0.02),
    )
    
    volume_path = volumes_dir / "synthetic_saturn.mha"
    save_volume_mha(volume, volume_path)
    
    # 2. Créer la config YAML
    print("\n[2/5] Création de la configuration...")
    config_content = f"""# Configuration test Double Saturne
name: synthetic_saturn

input:
  path: {volume_path}
  type: volume

layers:
  - name: spheroids
    iso_value: 195
    color: [0.9, 0.7, 0.3]  # Doré
    opacity: 1.0

  - name: connection
    iso_value: 175
    color: [0.8, 0.5, 0.2]  # Orange foncé
    opacity: 1.0

  - name: ring_horizontal
    iso_value: 148
    color: [0.6, 0.8, 0.9]  # Bleu clair
    opacity: 0.9

  - name: ring_tilted
    iso_value: 138
    color: [0.5, 0.9, 0.7]  # Vert menthe
    opacity: 0.9

processing:
  decimation_target: 0.15
  decimation_method: quadric
  smoothing: true
  smoothing_iterations: 20
  smoothing_pass_band: 0.08
  clean_mesh: true
  compute_normals: true
  fill_holes: false
  largest_component_only: false

output:
  scale_mm: 1.0
  format: ply
  export_intermediate: true
  metadata_json: true
"""
    
    config_path = configs_dir / "synthetic_saturn.yaml"
    config_path.write_text(config_content)
    print(f"Config créée: {config_path}")
    
    # 3. Charger et valider la config
    print("\n[3/5] Validation de la configuration...")
    sys.path.insert(0, str(base_dir / "src"))
    
    from mesh_pipeline.config import load_config, validate_config_file
    
    is_valid, msg = validate_config_file(config_path)
    print(f"  Validation: {msg}")
    
    if not is_valid:
        print("ERREUR: Configuration invalide!")
        return False
    
    config = load_config(config_path)
    print(f"  Nom: {config.name}")
    print(f"  Layers: {[l.name for l in config.layers]}")
    
    # 4. Exécuter le pipeline
    print("\n[4/5] Exécution du pipeline d'export...")
    from mesh_pipeline.export_meshes import run_pipeline
    
    report = run_pipeline(config, meshes_dir, preview_only=False)
    
    print(f"\n  Status: {report['status']}")
    print(f"  Temps total: {report['summary']['total_time_seconds']:.1f}s")
    print(f"  Triangles total: {report['summary']['total_triangles']:,}")
    
    for layer in report['layers']:
        status_icon = "✓" if layer['status'] == 'success' else "✗"
        if layer['status'] == 'success':
            print(f"  {status_icon} {layer['layer']}: {layer['stats']['final']['n_triangles']:,} triangles")
        else:
            print(f"  {status_icon} {layer['layer']}: {layer.get('error', 'unknown error')}")
    
    # 5. Contrôle qualité
    print("\n[5/5] Contrôle qualité des meshes...")
    from mesh_pipeline.qc_mesh import run_qc, print_summary, generate_report
    
    qc_results = run_qc(meshes_dir)
    
    if qc_results:
        print_summary(qc_results)
        
        # Sauvegarder le rapport QC
        qc_report_path = meshes_dir / "qc_report.csv"
        generate_report(qc_results, qc_report_path, "csv")
        print(f"\nRapport QC: {qc_report_path}")
    
    # Résumé final
    print("\n" + "=" * 60)
    print("RÉSUMÉ DU TEST")
    print("=" * 60)
    
    # Lister les fichiers créés
    print("\nFichiers créés:")
    for f in sorted(meshes_dir.glob("*")):
        size_kb = f.stat().st_size / 1024
        print(f"  - {f.name} ({size_kb:.1f} KB)")
    
    # Vérifier le succès
    success = (
        report['status'] in ('success', 'partial') and
        report['summary']['successful_layers'] > 0
    )
    
    if success:
        print("\n✓ TEST RÉUSSI!")
        print(f"\nPour visualiser les meshes, ouvrez les fichiers .ply avec:")
        print("  - MeshLab")
        print("  - Blender")
        print("  - ParaView")
    else:
        print("\n✗ TEST ÉCHOUÉ")
        for error in report.get('errors', []):
            print(f"  Erreur: {error}")
    
    return success


if __name__ == "__main__":
    try:
        success = run_pipeline_test()
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\nERREUR FATALE: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
