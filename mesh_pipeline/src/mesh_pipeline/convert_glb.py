#!/usr/bin/env python3
"""
Wrapper CLI pour la conversion vers GLB via Blender.

Usage:
    python -m mesh_pipeline.convert_glb --input meshes/ --output glb/
    python -m mesh_pipeline.convert_glb input.ply output.glb
"""

import argparse
import logging
import shutil
import subprocess
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def find_blender() -> str | None:
    """Trouve l'exécutable Blender."""
    # Chemins courants
    candidates = [
        "blender",  # Dans PATH
        "/usr/bin/blender",
        "/usr/local/bin/blender",
        "/snap/bin/blender",
        # macOS
        "/Applications/Blender.app/Contents/MacOS/Blender",
        # Windows (via WSL ou natif)
        "C:/Program Files/Blender Foundation/Blender 4.0/blender.exe",
        "C:/Program Files/Blender Foundation/Blender 3.6/blender.exe",
    ]

    for candidate in candidates:
        if shutil.which(candidate):
            return candidate

    return None


def run_blender_conversion(
    blender_path: str,
    script_path: Path,
    args: list[str],
) -> bool:
    """
    Exécute le script Blender de conversion.

    Args:
        blender_path: Chemin vers Blender
        script_path: Chemin vers convert_to_glb.py
        args: Arguments à passer au script

    Returns:
        True si succès
    """
    cmd = [
        blender_path,
        "--background",
        "--python", str(script_path),
        "--",
    ] + args

    logger.info(f"Running: {' '.join(cmd[:4])} -- ...")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=600,  # 10 minutes max
        )

        if result.returncode != 0:
            logger.error(f"Blender error:\n{result.stderr}")
            return False

        # Parser la sortie pour les messages importants
        for line in result.stdout.split("\n"):
            if "Exported:" in line or "Importing:" in line:
                logger.info(line.strip())

        return True

    except subprocess.TimeoutExpired:
        logger.error("Blender conversion timed out")
        return False
    except Exception as e:
        logger.error(f"Failed to run Blender: {e}")
        return False


def main():
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(
        description="Convert meshes to GLB using Blender",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Single file
  python -m mesh_pipeline.convert_glb input.ply output.glb

  # Directory (separate files)
  python -m mesh_pipeline.convert_glb --input meshes/ --output glb/

  # Directory (combined)
  python -m mesh_pipeline.convert_glb --input meshes/ --output glb/ --combine

  # With transformations
  python -m mesh_pipeline.convert_glb input.obj output.glb --scale 0.001 --center
        """,
    )

    # Mode fichier
    parser.add_argument("input_file", nargs="?", help="Input mesh file")
    parser.add_argument("output_file", nargs="?", help="Output GLB file")

    # Mode dossier
    parser.add_argument("--input", "-i", help="Input directory")
    parser.add_argument("--output", "-o", help="Output directory")
    parser.add_argument("--combine", action="store_true", help="Combine into single GLB")

    # Transformations
    parser.add_argument("--scale", type=float, default=1.0, help="Scale factor")
    parser.add_argument("--rotate-x", type=float, default=0.0, help="Rotation X (deg)")
    parser.add_argument("--rotate-y", type=float, default=0.0, help="Rotation Y (deg)")
    parser.add_argument("--rotate-z", type=float, default=0.0, help="Rotation Z (deg)")
    parser.add_argument("--center", action="store_true", help="Center at origin")

    # Options
    parser.add_argument("--blender", help="Path to Blender executable")
    parser.add_argument("--dry-run", action="store_true", help="Show command without running")

    args = parser.parse_args()

    # Trouver Blender
    blender_path = args.blender or find_blender()
    if not blender_path:
        logger.error(
            "Blender not found. Install Blender or specify path with --blender"
        )
        sys.exit(1)

    logger.info(f"Using Blender: {blender_path}")

    # Trouver le script de conversion
    script_path = Path(__file__).parent.parent.parent / "scripts" / "convert_to_glb.py"
    if not script_path.exists():
        # Fallback: chercher dans le package
        script_path = Path(__file__).parent / "scripts" / "convert_to_glb.py"

    if not script_path.exists():
        logger.error(f"Conversion script not found: {script_path}")
        sys.exit(1)

    # Construire les arguments pour le script Blender
    blender_args = []

    # Mode dossier
    if args.input:
        if not args.output:
            logger.error("--output required with --input")
            sys.exit(1)

        blender_args.extend(["--input-dir", str(Path(args.input).absolute())])
        blender_args.extend(["--output-dir", str(Path(args.output).absolute())])

        if args.combine:
            blender_args.append("--combine")

    # Mode fichier
    elif args.input_file and args.output_file:
        blender_args.append(str(Path(args.input_file).absolute()))
        blender_args.append(str(Path(args.output_file).absolute()))

    else:
        parser.print_help()
        sys.exit(1)

    # Transformations
    if args.scale != 1.0:
        blender_args.extend(["--scale", str(args.scale)])
    if args.rotate_x != 0:
        blender_args.extend(["--rotate-x", str(args.rotate_x)])
    if args.rotate_y != 0:
        blender_args.extend(["--rotate-y", str(args.rotate_y)])
    if args.rotate_z != 0:
        blender_args.extend(["--rotate-z", str(args.rotate_z)])
    if args.center:
        blender_args.append("--center")

    # Dry run
    if args.dry_run:
        cmd = f"{blender_path} --background --python {script_path} -- {' '.join(blender_args)}"
        print(f"Would run:\n{cmd}")
        sys.exit(0)

    # Exécuter
    success = run_blender_conversion(blender_path, script_path, blender_args)

    if success:
        logger.info("Conversion complete")
        sys.exit(0)
    else:
        logger.error("Conversion failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
