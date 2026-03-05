#!/usr/bin/env python3
"""
Visualisation des meshes Double Saturne avec PyVista.
"""

import pyvista as pv
from pathlib import Path

# Chemin vers les meshes
mesh_dir = Path(__file__).parent.parent.parent / "data" / "meshes" / "synthetic_saturn"

# Couleurs définies dans la config
colors = {
    "spheroids": [0.9, 0.7, 0.3],      # Doré
    "connection": [0.8, 0.5, 0.2],     # Orange foncé
    "ring_horizontal": [0.6, 0.8, 0.9], # Bleu clair
    "ring_tilted": [0.5, 0.9, 0.7],    # Vert menthe
}

# Charger les meshes PLY
print("Chargement des meshes...")
meshes = {}
for name in colors.keys():
    ply_path = mesh_dir / f"{name}.ply"
    if ply_path.exists():
        meshes[name] = pv.read(str(ply_path))
        print(f"  {name}: {meshes[name].n_points:,} points, {meshes[name].n_cells:,} faces")

if not meshes:
    print("Aucun mesh trouvé!")
    exit(1)

# Créer le plotter
print("\nOuverture de la visualisation...")
plotter = pv.Plotter(window_size=[1400, 1000])
plotter.set_background("white")

# Ajouter chaque mesh avec sa couleur
for name, mesh in meshes.items():
    color = colors.get(name, [0.8, 0.8, 0.8])
    opacity = 0.9 if "ring" in name else 1.0
    plotter.add_mesh(
        mesh,
        color=color,
        opacity=opacity,
        smooth_shading=True,
        label=name,
    )

# Ajouter la légende et les axes
plotter.add_legend(bcolor='white', face='circle')
plotter.add_axes()

# Titre
plotter.add_title("Double Saturne - Meshes Synthétiques", font_size=14)

# Afficher
print("Contrôles: Clic gauche=rotation, Molette=zoom, Clic droit=pan")
print("Appuyez sur 'q' pour quitter")
plotter.show()
