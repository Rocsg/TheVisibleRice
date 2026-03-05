#!/usr/bin/env python3
"""
Script Blender headless pour convertir OBJ/PLY vers GLB.

Usage:
    blender --background --python convert_to_glb.py -- input.obj output.glb
    blender --background --python convert_to_glb.py -- --input-dir meshes/ --output-dir glb/ --combine

Arguments après '--':
    input_file          Fichier d'entrée (OBJ, PLY, STL)
    output_file         Fichier de sortie (GLB ou GLTF)

    --input-dir DIR     Dossier contenant les meshes à convertir
    --output-dir DIR    Dossier de sortie
    --combine           Combiner tous les meshes en un seul GLB
    --scale FACTOR      Facteur d'échelle (default: 1.0)
    --rotate-x DEG      Rotation autour de X (default: 0)
    --rotate-y DEG      Rotation autour de Y (default: 0)
    --rotate-z DEG      Rotation autour de Z (default: 0)
    --center            Centrer le mesh à l'origine
    --apply-transforms  Appliquer les transformations avant export
"""

import argparse
import sys
from pathlib import Path

# Vérifier qu'on est dans Blender
try:
    import bpy
    import mathutils
except ImportError:
    print("Error: This script must be run from Blender")
    print("Usage: blender --background --python convert_to_glb.py -- [args]")
    sys.exit(1)


def clear_scene():
    """Supprime tous les objets de la scène."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete()

    # Supprimer aussi les données orphelines
    for mesh in bpy.data.meshes:
        bpy.data.meshes.remove(mesh)
    for material in bpy.data.materials:
        bpy.data.materials.remove(material)


def import_mesh(filepath: Path) -> list:
    """
    Importe un mesh dans Blender.

    Args:
        filepath: Chemin vers le fichier mesh

    Returns:
        Liste des objets importés
    """
    filepath = Path(filepath)
    suffix = filepath.suffix.lower()

    # Désélectionner tout
    bpy.ops.object.select_all(action="DESELECT")

    # Importer selon le format - support Blender 3.x et 4.x
    if suffix == ".obj":
        # Blender 4.x utilise wm.obj_import, 3.x utilise import_scene.obj
        try:
            bpy.ops.wm.obj_import(filepath=str(filepath))
        except AttributeError:
            bpy.ops.import_scene.obj(filepath=str(filepath))
    elif suffix == ".ply":
        try:
            bpy.ops.wm.ply_import(filepath=str(filepath))
        except AttributeError:
            bpy.ops.import_mesh.ply(filepath=str(filepath))
    elif suffix == ".stl":
        try:
            bpy.ops.wm.stl_import(filepath=str(filepath))
        except AttributeError:
            bpy.ops.import_mesh.stl(filepath=str(filepath))
    else:
        raise ValueError(f"Unsupported format: {suffix}")

    # Retourner les objets sélectionnés (ceux qui viennent d'être importés)
    return list(bpy.context.selected_objects)


def apply_transforms(
    obj,
    scale: float = 1.0,
    rotate_x: float = 0.0,
    rotate_y: float = 0.0,
    rotate_z: float = 0.0,
    center: bool = False,
):
    """
    Applique des transformations à un objet.

    Args:
        obj: Objet Blender
        scale: Facteur d'échelle
        rotate_x: Rotation X en degrés
        rotate_y: Rotation Y en degrés
        rotate_z: Rotation Z en degrés
        center: Centrer à l'origine
    """
    import math

    # Sélectionner l'objet
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Échelle
    if scale != 1.0:
        obj.scale = (scale, scale, scale)

    # Rotations
    if rotate_x != 0:
        obj.rotation_euler[0] = math.radians(rotate_x)
    if rotate_y != 0:
        obj.rotation_euler[1] = math.radians(rotate_y)
    if rotate_z != 0:
        obj.rotation_euler[2] = math.radians(rotate_z)

    # Appliquer les transformations
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)

    # Centrer
    if center:
        bpy.ops.object.origin_set(type="ORIGIN_GEOMETRY", center="BOUNDS")
        obj.location = (0, 0, 0)


def create_material(name: str, color: tuple = None) -> "bpy.types.Material":
    """
    Crée un matériau simple.

    Args:
        name: Nom du matériau
        color: Couleur RGBA (0-1)

    Returns:
        Matériau Blender
    """
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True

    if color:
        # Configurer le shader principled BSDF
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*color[:3], 1.0)
            if len(color) > 3:
                bsdf.inputs["Alpha"].default_value = color[3]

    return mat


def export_glb(
    output_path: Path,
    apply_transforms_flag: bool = True,
):
    """
    Exporte la scène en GLB/GLTF.

    Args:
        output_path: Chemin de sortie
        apply_transforms_flag: Appliquer les transformations
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Sélectionner tous les meshes
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            obj.select_set(True)

    # Déterminer le format
    if output_path.suffix.lower() == ".glb":
        export_format = "GLB"
    else:
        export_format = "GLTF_SEPARATE"

    # Exporter
    bpy.ops.export_scene.gltf(
        filepath=str(output_path),
        export_format=export_format,
        use_selection=False,  # Tout exporter
        export_apply=apply_transforms_flag,
        export_texcoords=True,
        export_normals=True,
        export_colors=True,
        export_materials="EXPORT",
        export_yup=True,  # Convention glTF: Y-up
    )

    print(f"Exported: {output_path}")


def convert_single_file(
    input_path: Path,
    output_path: Path,
    scale: float = 1.0,
    rotate_x: float = 0.0,
    rotate_y: float = 0.0,
    rotate_z: float = 0.0,
    center: bool = False,
    apply_transforms_flag: bool = True,
):
    """
    Convertit un fichier mesh unique vers GLB.
    """
    clear_scene()

    print(f"Importing: {input_path}")
    objects = import_mesh(input_path)

    if not objects:
        print(f"Warning: No objects imported from {input_path}")
        return

    # Appliquer les transformations
    for obj in objects:
        if obj.type == "MESH":
            apply_transforms(obj, scale, rotate_x, rotate_y, rotate_z, center)

    export_glb(output_path, apply_transforms_flag)


def convert_directory(
    input_dir: Path,
    output_dir: Path,
    combine: bool = False,
    scale: float = 1.0,
    rotate_x: float = 0.0,
    rotate_y: float = 0.0,
    rotate_z: float = 0.0,
    center: bool = False,
    apply_transforms_flag: bool = True,
):
    """
    Convertit tous les meshes d'un dossier.

    Args:
        input_dir: Dossier d'entrée
        output_dir: Dossier de sortie
        combine: Combiner tous les meshes en un seul GLB
        ... autres paramètres de transformation
    """
    input_dir = Path(input_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Trouver tous les fichiers mesh
    mesh_files = (
        list(input_dir.glob("*.obj"))
        + list(input_dir.glob("*.ply"))
        + list(input_dir.glob("*.stl"))
    )

    if not mesh_files:
        print(f"No mesh files found in {input_dir}")
        return

    print(f"Found {len(mesh_files)} mesh files")

    if combine:
        # Importer tous les meshes dans une seule scène
        clear_scene()

        for mesh_file in mesh_files:
            print(f"Importing: {mesh_file.name}")
            objects = import_mesh(mesh_file)

            for obj in objects:
                if obj.type == "MESH":
                    # Renommer l'objet selon le fichier source
                    obj.name = mesh_file.stem
                    apply_transforms(obj, scale, rotate_x, rotate_y, rotate_z, center)

        # Exporter le GLB combiné
        output_path = output_dir / "combined.glb"
        export_glb(output_path, apply_transforms_flag)

    else:
        # Convertir chaque fichier séparément
        for mesh_file in mesh_files:
            output_path = output_dir / f"{mesh_file.stem}.glb"
            convert_single_file(
                mesh_file,
                output_path,
                scale,
                rotate_x,
                rotate_y,
                rotate_z,
                center,
                apply_transforms_flag,
            )


def main():
    """Point d'entrée principal."""
    # Récupérer les arguments après '--'
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser(description="Convert mesh files to GLB")

    # Mode fichier unique
    parser.add_argument("input_file", nargs="?", help="Input mesh file")
    parser.add_argument("output_file", nargs="?", help="Output GLB file")

    # Mode dossier
    parser.add_argument("--input-dir", help="Input directory with meshes")
    parser.add_argument("--output-dir", help="Output directory for GLB files")
    parser.add_argument("--combine", action="store_true", help="Combine all meshes into one GLB")

    # Transformations
    parser.add_argument("--scale", type=float, default=1.0, help="Scale factor")
    parser.add_argument("--rotate-x", type=float, default=0.0, help="Rotation X (degrees)")
    parser.add_argument("--rotate-y", type=float, default=0.0, help="Rotation Y (degrees)")
    parser.add_argument("--rotate-z", type=float, default=0.0, help="Rotation Z (degrees)")
    parser.add_argument("--center", action="store_true", help="Center mesh at origin")
    parser.add_argument(
        "--no-apply-transforms",
        action="store_true",
        help="Don't apply transforms before export",
    )

    args = parser.parse_args(argv)

    apply_transforms_flag = not args.no_apply_transforms

    # Mode dossier
    if args.input_dir:
        if not args.output_dir:
            print("Error: --output-dir required with --input-dir")
            sys.exit(1)

        convert_directory(
            Path(args.input_dir),
            Path(args.output_dir),
            combine=args.combine,
            scale=args.scale,
            rotate_x=args.rotate_x,
            rotate_y=args.rotate_y,
            rotate_z=args.rotate_z,
            center=args.center,
            apply_transforms_flag=apply_transforms_flag,
        )

    # Mode fichier unique
    elif args.input_file and args.output_file:
        convert_single_file(
            Path(args.input_file),
            Path(args.output_file),
            scale=args.scale,
            rotate_x=args.rotate_x,
            rotate_y=args.rotate_y,
            rotate_z=args.rotate_z,
            center=args.center,
            apply_transforms_flag=apply_transforms_flag,
        )

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
