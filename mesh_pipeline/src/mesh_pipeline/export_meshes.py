#!/usr/bin/env python3
"""
Script CLI principal pour l'export de meshes depuis des volumes 3D.

Usage:
    python -m mesh_pipeline.export_meshes --config configs/dataset.yaml --output output/

    Options:
        --preview    Affiche les stats sans exporter
        --dry-run    Valide la config sans traitement
"""

import argparse
import json
import logging
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from tqdm import tqdm

from .config import PipelineConfig, load_config
from .mesh_export import export_obj, export_ply, load_mesh
from .mesh_processing import (
    extract_isosurface,
    get_mesh_stats,
    process_mesh_pipeline,
    scale_mesh,
)
from .volume_loader import get_volume_stats, load_volume, set_volume_spacing

# Configuration logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


def process_layer(
    volume_data,
    layer_config,
    processing_config,
    output_config,
    output_dir: Path,
    preview_only: bool = False,
) -> dict[str, Any]:
    """
    Traite une couche anatomique.

    Args:
        volume_data: Volume VTK
        layer_config: Configuration de la couche
        processing_config: Configuration de traitement
        output_config: Configuration de sortie
        output_dir: Dossier de sortie
        preview_only: Si True, pas d'export

    Returns:
        Dictionnaire avec stats et métadonnées
    """
    layer_name = layer_config.name
    iso_value = layer_config.iso_value

    logger.info(f"Processing layer: {layer_name} (iso={iso_value})")

    # Timer
    start_time = time.time()

    # 1. Extraction isosurface
    logger.info("  Extracting isosurface...")
    mesh = extract_isosurface(volume_data, iso_value)

    stats_raw = get_mesh_stats(mesh)
    logger.info(f"  Raw mesh: {stats_raw.n_triangles:,} triangles")

    if stats_raw.n_triangles == 0:
        logger.warning(f"  Layer {layer_name}: No geometry extracted at iso={iso_value}")
        return {
            "layer": layer_name,
            "iso_value": iso_value,
            "status": "empty",
            "error": "No geometry extracted",
        }

    # 2. Traitement mesh
    # Déterminer les paramètres (layer override ou global)
    decimation_target = layer_config.decimation_target or processing_config.decimation_target
    smoothing = layer_config.smoothing if layer_config.smoothing is not None else processing_config.smoothing

    logger.info(f"  Processing mesh (decimate={decimation_target}, smooth={smoothing})...")

    mesh = process_mesh_pipeline(
        mesh,
        clean=processing_config.clean_mesh,
        triangulate=True,
        decimate=True,
        decimation_target=1.0 - decimation_target,  # VTK: reduction ratio
        decimation_method=processing_config.decimation_method,
        smooth=smoothing,
        smoothing_iterations=processing_config.smoothing_iterations,
        smoothing_pass_band=processing_config.smoothing_pass_band,
        compute_normals_flag=processing_config.compute_normals,
        normals_splitting=processing_config.normals_splitting,
        normals_consistency=processing_config.normals_consistency,
        fill_holes_flag=processing_config.fill_holes,
        largest_component_only=processing_config.largest_component_only,
    )

    # 3. Mise à l'échelle si nécessaire
    if output_config.scale_mm != 1.0:
        logger.info(f"  Scaling mesh by {output_config.scale_mm}...")
        mesh = scale_mesh(mesh, output_config.scale_mm)

    # Stats finales
    stats_final = get_mesh_stats(mesh)
    processing_time = time.time() - start_time

    logger.info(f"  Final mesh: {stats_final.n_triangles:,} triangles")
    logger.info(f"  Reduction: {(1 - stats_final.n_triangles / stats_raw.n_triangles) * 100:.1f}%")

    # 4. Export
    output_files = []

    if not preview_only:
        # Export OBJ
        if output_config.export_intermediate or output_config.format == "obj":
            obj_path = output_dir / f"{layer_name}.obj"
            export_obj(mesh, obj_path)
            output_files.append(str(obj_path))
            logger.info(f"  Exported: {obj_path.name}")

        # Export PLY
        if output_config.export_intermediate or output_config.format == "ply":
            # Convertir couleur float [0,1] en int [0,255]
            color_int = tuple(int(c * 255) for c in layer_config.color)
            ply_path = output_dir / f"{layer_name}.ply"
            export_ply(mesh, ply_path, color=color_int)
            output_files.append(str(ply_path))
            logger.info(f"  Exported: {ply_path.name}")

    # Résultat
    return {
        "layer": layer_name,
        "iso_value": iso_value,
        "status": "success",
        "stats": {
            "raw": {
                "n_triangles": stats_raw.n_triangles,
                "n_points": stats_raw.n_points,
            },
            "final": stats_final.to_dict(),
            "reduction_percent": (1 - stats_final.n_triangles / stats_raw.n_triangles) * 100,
        },
        "processing": {
            "decimation_target": decimation_target,
            "smoothing": smoothing,
            "time_seconds": processing_time,
        },
        "color": layer_config.color,
        "opacity": layer_config.opacity,
        "output_files": output_files,
    }


def run_pipeline(
    config: PipelineConfig,
    output_dir: Path,
    preview_only: bool = False,
) -> dict[str, Any]:
    """
    Exécute le pipeline complet.

    Args:
        config: Configuration du pipeline
        output_dir: Dossier de sortie
        preview_only: Si True, pas d'export

    Returns:
        Rapport complet du traitement
    """
    start_time = time.time()
    timestamp = datetime.now().isoformat()

    logger.info(f"Starting pipeline: {config.name}")
    logger.info(f"Input: {config.input.path}")
    logger.info(f"Output: {output_dir}")
    logger.info(f"Layers: {len(config.layers)}")

    # Créer le dossier de sortie
    if not preview_only:
        output_dir.mkdir(parents=True, exist_ok=True)

    # Rapport
    report = {
        "name": config.name,
        "timestamp": timestamp,
        "input": {
            "path": config.input.path,
            "type": config.input.type,
        },
        "output_dir": str(output_dir),
        "preview_only": preview_only,
        "layers": [],
        "errors": [],
    }

    # Charger les données d'entrée
    if config.input.type == "volume":
        logger.info("Loading volume...")
        try:
            volume_data, volume_metadata = load_volume(config.input.path)
            report["input"]["metadata"] = volume_metadata

            # Appliquer voxel size si spécifié
            if config.input.voxel_size_mm:
                set_volume_spacing(volume_data, config.input.voxel_size_mm)
                logger.info(f"Applied voxel size: {config.input.voxel_size_mm}")

            # Stats du volume
            vol_stats = get_volume_stats(volume_data)
            report["input"]["stats"] = vol_stats
            logger.info(f"Volume: {volume_metadata['dimensions']}, range: {vol_stats['min']:.0f}-{vol_stats['max']:.0f}")

        except Exception as e:
            logger.error(f"Failed to load volume: {e}")
            report["errors"].append(f"Volume load error: {e}")
            report["status"] = "failed"
            return report

        # Traiter chaque couche
        for layer_config in tqdm(config.layers, desc="Layers"):
            try:
                layer_result = process_layer(
                    volume_data,
                    layer_config,
                    config.processing,
                    config.output,
                    output_dir,
                    preview_only,
                )
                report["layers"].append(layer_result)
            except Exception as e:
                logger.error(f"Error processing layer {layer_config.name}: {e}")
                report["layers"].append({
                    "layer": layer_config.name,
                    "status": "error",
                    "error": str(e),
                })
                report["errors"].append(f"Layer {layer_config.name}: {e}")

    elif config.input.type == "mesh":
        # Mode mesh: charger et retraiter un mesh existant
        logger.info("Loading mesh...")
        try:
            mesh = load_mesh(config.input.path)
            stats = get_mesh_stats(mesh)
            report["input"]["stats"] = stats.to_dict()
            logger.info(f"Loaded mesh: {stats.n_triangles:,} triangles")

            # Traiter avec les paramètres de processing
            # Pour un mesh unique, on utilise la première layer comme config
            if config.layers:
                layer_config = config.layers[0]
                mesh = process_mesh_pipeline(
                    mesh,
                    clean=config.processing.clean_mesh,
                    triangulate=True,
                    decimate=True,
                    decimation_target=1.0 - config.processing.decimation_target,
                    decimation_method=config.processing.decimation_method,
                    smooth=config.processing.smoothing,
                    smoothing_iterations=config.processing.smoothing_iterations,
                    compute_normals_flag=config.processing.compute_normals,
                )

                stats_final = get_mesh_stats(mesh)

                if not preview_only:
                    obj_path = output_dir / f"{layer_config.name}.obj"
                    export_obj(mesh, obj_path)

                    ply_path = output_dir / f"{layer_config.name}.ply"
                    color_int = tuple(int(c * 255) for c in layer_config.color)
                    export_ply(mesh, ply_path, color=color_int)

                report["layers"].append({
                    "layer": layer_config.name,
                    "status": "success",
                    "stats": {"final": stats_final.to_dict()},
                })

        except Exception as e:
            logger.error(f"Failed to process mesh: {e}")
            report["errors"].append(f"Mesh processing error: {e}")
            report["status"] = "failed"
            return report

    # Résumé
    total_time = time.time() - start_time
    total_triangles = sum(
        layer.get("stats", {}).get("final", {}).get("n_triangles", 0)
        for layer in report["layers"]
        if layer.get("status") == "success"
    )
    successful_layers = sum(1 for layer in report["layers"] if layer.get("status") == "success")

    report["summary"] = {
        "total_time_seconds": total_time,
        "total_triangles": total_triangles,
        "successful_layers": successful_layers,
        "total_layers": len(config.layers),
        "errors_count": len(report["errors"]),
    }

    report["status"] = "success" if not report["errors"] else "partial"

    logger.info(f"Pipeline complete in {total_time:.1f}s")
    logger.info(f"Total: {total_triangles:,} triangles across {successful_layers} layers")

    # Sauvegarder le rapport
    if not preview_only and config.output.metadata_json:
        report_path = output_dir / "export_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        logger.info(f"Report saved: {report_path}")

    return report


def main():
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(
        description="Export meshes from 3D volumes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python -m mesh_pipeline.export_meshes --config configs/rice.yaml --output meshes/
  python -m mesh_pipeline.export_meshes --config configs/rice.yaml --preview
  python -m mesh_pipeline.export_meshes --config configs/rice.yaml --dry-run
        """,
    )

    parser.add_argument(
        "--config", "-c",
        required=True,
        help="Path to YAML config file",
    )
    parser.add_argument(
        "--output", "-o",
        default=None,
        help="Output directory (default: from config or ./output/)",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Preview stats without exporting files",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate config without processing",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Charger la configuration
    try:
        config = load_config(args.config)
        logger.info(f"Loaded config: {config.name}")
    except Exception as e:
        logger.error(f"Failed to load config: {e}")
        sys.exit(1)

    # Dry run: juste valider
    if args.dry_run:
        logger.info("Config validation successful")
        logger.info(f"  Input: {config.input.path} ({config.input.type})")
        logger.info(f"  Layers: {[layer.name for layer in config.layers]}")
        logger.info(f"  Output format: {config.output.format}")
        sys.exit(0)

    # Déterminer le dossier de sortie
    output_dir = Path(args.output) if args.output else Path("output") / config.name

    # Exécuter le pipeline
    try:
        report = run_pipeline(config, output_dir, preview_only=args.preview)

        if report["status"] == "failed":
            sys.exit(1)
        elif report["errors"]:
            logger.warning(f"Completed with {len(report['errors'])} error(s)")
            sys.exit(0)
        else:
            logger.info("Pipeline completed successfully")
            sys.exit(0)

    except KeyboardInterrupt:
        logger.warning("Interrupted by user")
        sys.exit(130)
    except Exception as e:
        logger.error(f"Pipeline failed: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
