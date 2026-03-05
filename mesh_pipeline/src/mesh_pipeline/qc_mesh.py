#!/usr/bin/env python3
"""
Script de contrôle qualité automatique des meshes exportés.

Vérifie:
- Nombre de triangles (budgets Quest)
- Composantes connexes
- Orientation des normales
- Bounding box et échelle
- Taille des fichiers

Usage:
    python -m mesh_pipeline.qc_mesh --input meshes/ --report qc_report.csv
"""

import argparse
import csv
import json
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
except ImportError as e:
    raise ImportError("VTK is required. Install with: pip install vtk") from e

import numpy as np

# Configuration logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


# Seuils par défaut pour Quest
DEFAULT_THRESHOLDS = {
    "max_triangles_per_mesh": 500_000,      # Max par mesh
    "max_triangles_total": 1_000_000,       # Max total scène
    "max_file_size_mb": 100,                # Max taille fichier MB
    "max_total_size_mb": 500,               # Max taille totale MB
    "max_components": 10,                   # Max composantes connexes
    "min_triangles": 100,                   # Min triangles (sinon suspect)
    "bbox_max_dimension_mm": 1000,          # Max dimension bbox
    "bbox_min_dimension_mm": 0.1,           # Min dimension bbox
}


@dataclass
class MeshQCResult:
    """Résultat du QC pour un mesh."""

    filename: str
    path: str
    file_size_mb: float
    n_points: int
    n_triangles: int
    n_cells: int
    n_components: int
    bounds: dict[str, float]
    dimensions: dict[str, float]
    center: dict[str, float]
    volume: float | None
    surface_area: float | None
    has_normals: bool
    normals_consistent: bool | None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    status: str = "ok"

    def to_dict(self) -> dict[str, Any]:
        """Convertit en dictionnaire."""
        return {
            "filename": self.filename,
            "path": self.path,
            "file_size_mb": self.file_size_mb,
            "n_points": self.n_points,
            "n_triangles": self.n_triangles,
            "n_cells": self.n_cells,
            "n_components": self.n_components,
            "bounds": self.bounds,
            "dimensions": self.dimensions,
            "center": self.center,
            "volume": self.volume,
            "surface_area": self.surface_area,
            "has_normals": self.has_normals,
            "normals_consistent": self.normals_consistent,
            "warnings": self.warnings,
            "errors": self.errors,
            "status": self.status,
        }

    def to_csv_row(self) -> dict[str, Any]:
        """Convertit en ligne CSV (aplatie)."""
        return {
            "filename": self.filename,
            "file_size_mb": round(self.file_size_mb, 2),
            "n_triangles": self.n_triangles,
            "n_points": self.n_points,
            "n_components": self.n_components,
            "dim_x_mm": round(self.dimensions["x"], 3),
            "dim_y_mm": round(self.dimensions["y"], 3),
            "dim_z_mm": round(self.dimensions["z"], 3),
            "has_normals": self.has_normals,
            "normals_consistent": self.normals_consistent,
            "volume": round(self.volume, 6) if self.volume else None,
            "surface_area": round(self.surface_area, 6) if self.surface_area else None,
            "status": self.status,
            "warnings": "; ".join(self.warnings),
            "errors": "; ".join(self.errors),
        }


def load_mesh_for_qc(path: Path) -> vtk.vtkPolyData:
    """Charge un mesh pour QC."""
    suffix = path.suffix.lower()

    if suffix == ".obj":
        reader = vtk.vtkOBJReader()
    elif suffix == ".ply":
        reader = vtk.vtkPLYReader()
    elif suffix == ".stl":
        reader = vtk.vtkSTLReader()
    elif suffix in (".glb", ".gltf"):
        # VTK ne supporte pas nativement glTF, on skip
        raise ValueError(f"GLB/GLTF not supported for QC, use OBJ/PLY")
    else:
        raise ValueError(f"Unsupported format: {suffix}")

    reader.SetFileName(str(path))
    reader.Update()

    return reader.GetOutput()


def count_components(poly_data: vtk.vtkPolyData) -> int:
    """Compte les composantes connexes."""
    connectivity = vtk.vtkPolyDataConnectivityFilter()
    connectivity.SetInputData(poly_data)
    connectivity.SetExtractionModeToAllRegions()
    connectivity.ColorRegionsOn()
    connectivity.Update()

    return connectivity.GetNumberOfExtractedRegions()


def check_normals(poly_data: vtk.vtkPolyData) -> tuple[bool, bool | None]:
    """
    Vérifie les normales.

    Returns:
        (has_normals, normals_consistent)
    """
    # Vérifier si les normales existent
    point_normals = poly_data.GetPointData().GetNormals()
    cell_normals = poly_data.GetCellData().GetNormals()

    has_normals = point_normals is not None or cell_normals is not None

    if not has_normals:
        return False, None

    # Vérifier la cohérence (orientation)
    # On utilise vtkPolyDataNormals pour détecter les inversions
    normals_filter = vtk.vtkPolyDataNormals()
    normals_filter.SetInputData(poly_data)
    normals_filter.ConsistencyOn()
    normals_filter.AutoOrientNormalsOn()
    normals_filter.Update()

    # Comparer les normales avant/après
    # Si peu de changements, les normales étaient cohérentes
    if point_normals is not None:
        original = vtk_to_numpy(point_normals)
        corrected = vtk_to_numpy(
            normals_filter.GetOutput().GetPointData().GetNormals()
        )

        if original.shape == corrected.shape:
            # Calculer la différence moyenne
            diff = np.abs(original - corrected).mean()
            normals_consistent = diff < 0.1  # Seuil arbitraire
        else:
            normals_consistent = None
    else:
        normals_consistent = None

    return has_normals, normals_consistent


def analyze_mesh(
    path: Path,
    thresholds: dict[str, float] | None = None,
) -> MeshQCResult:
    """
    Analyse un mesh et retourne le résultat QC.

    Args:
        path: Chemin vers le fichier mesh
        thresholds: Seuils personnalisés

    Returns:
        MeshQCResult
    """
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS

    warnings = []
    errors = []

    # Infos fichier
    file_size_mb = path.stat().st_size / (1024 * 1024)

    # Charger le mesh
    try:
        mesh = load_mesh_for_qc(path)
    except Exception as e:
        return MeshQCResult(
            filename=path.name,
            path=str(path),
            file_size_mb=file_size_mb,
            n_points=0,
            n_triangles=0,
            n_cells=0,
            n_components=0,
            bounds={},
            dimensions={},
            center={},
            volume=None,
            surface_area=None,
            has_normals=False,
            normals_consistent=None,
            errors=[f"Failed to load: {e}"],
            status="error",
        )

    # Statistiques de base
    n_points = mesh.GetNumberOfPoints()
    n_triangles = mesh.GetNumberOfPolys()
    n_cells = mesh.GetNumberOfCells()

    # Composantes connexes
    n_components = count_components(mesh)

    # Bounding box
    bounds = mesh.GetBounds()
    bounds_dict = {
        "x_min": bounds[0],
        "x_max": bounds[1],
        "y_min": bounds[2],
        "y_max": bounds[3],
        "z_min": bounds[4],
        "z_max": bounds[5],
    }

    dimensions = {
        "x": bounds[1] - bounds[0],
        "y": bounds[3] - bounds[2],
        "z": bounds[5] - bounds[4],
    }

    center = mesh.GetCenter()
    center_dict = {"x": center[0], "y": center[1], "z": center[2]}

    # Volume et surface
    volume = None
    surface_area = None
    try:
        mass_props = vtk.vtkMassProperties()
        mass_props.SetInputData(mesh)
        mass_props.Update()
        volume = mass_props.GetVolume()
        surface_area = mass_props.GetSurfaceArea()
    except Exception:
        pass

    # Normales
    has_normals, normals_consistent = check_normals(mesh)

    # === Vérifications ===

    # Triangles
    if n_triangles > thresholds["max_triangles_per_mesh"]:
        warnings.append(
            f"High triangle count: {n_triangles:,} > {thresholds['max_triangles_per_mesh']:,}"
        )
    if n_triangles < thresholds["min_triangles"]:
        warnings.append(f"Very low triangle count: {n_triangles:,}")

    # Taille fichier
    if file_size_mb > thresholds["max_file_size_mb"]:
        warnings.append(
            f"Large file: {file_size_mb:.1f}MB > {thresholds['max_file_size_mb']}MB"
        )

    # Composantes
    if n_components > thresholds["max_components"]:
        warnings.append(
            f"Many components: {n_components} > {thresholds['max_components']}"
        )

    # Dimensions
    max_dim = max(dimensions.values())
    min_dim = min(dimensions.values())

    if max_dim > thresholds["bbox_max_dimension_mm"]:
        warnings.append(f"Large dimension: {max_dim:.1f}mm")
    if min_dim < thresholds["bbox_min_dimension_mm"]:
        warnings.append(f"Very small dimension: {min_dim:.4f}mm")

    # Normales
    if not has_normals:
        warnings.append("No normals")
    elif normals_consistent is False:
        warnings.append("Inconsistent normals orientation")

    # Mesh vide
    if n_triangles == 0:
        errors.append("Empty mesh (no triangles)")

    # Déterminer le statut
    if errors:
        status = "error"
    elif warnings:
        status = "warning"
    else:
        status = "ok"

    return MeshQCResult(
        filename=path.name,
        path=str(path),
        file_size_mb=file_size_mb,
        n_points=n_points,
        n_triangles=n_triangles,
        n_cells=n_cells,
        n_components=n_components,
        bounds=bounds_dict,
        dimensions=dimensions,
        center=center_dict,
        volume=volume,
        surface_area=surface_area,
        has_normals=has_normals,
        normals_consistent=normals_consistent,
        warnings=warnings,
        errors=errors,
        status=status,
    )


def run_qc(
    input_path: Path,
    thresholds: dict[str, float] | None = None,
) -> list[MeshQCResult]:
    """
    Exécute le QC sur un dossier ou fichier.

    Args:
        input_path: Chemin vers dossier ou fichier
        thresholds: Seuils personnalisés

    Returns:
        Liste des résultats QC
    """
    results = []

    if input_path.is_file():
        files = [input_path]
    else:
        # Trouver tous les meshes
        files = (
            list(input_path.glob("*.obj"))
            + list(input_path.glob("*.ply"))
            + list(input_path.glob("*.stl"))
        )

    if not files:
        logger.warning(f"No mesh files found in {input_path}")
        return results

    logger.info(f"Analyzing {len(files)} mesh files...")

    for mesh_file in files:
        logger.info(f"  {mesh_file.name}")
        result = analyze_mesh(mesh_file, thresholds)
        results.append(result)

        # Log des problèmes
        for warning in result.warnings:
            logger.warning(f"    ⚠ {warning}")
        for error in result.errors:
            logger.error(f"    ✗ {error}")

    return results


def generate_report(
    results: list[MeshQCResult],
    output_path: Path | None = None,
    format: str = "csv",
) -> str:
    """
    Génère un rapport QC.

    Args:
        results: Liste des résultats
        output_path: Chemin de sortie (optionnel)
        format: 'csv' ou 'json'

    Returns:
        Contenu du rapport
    """
    if format == "csv":
        if not results:
            return ""

        # Générer CSV
        rows = [r.to_csv_row() for r in results]
        fieldnames = list(rows[0].keys())

        if output_path:
            with open(output_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(rows)
            return str(output_path)
        else:
            import io
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
            return output.getvalue()

    elif format == "json":
        data = {
            "summary": {
                "total_files": len(results),
                "total_triangles": sum(r.n_triangles for r in results),
                "total_size_mb": sum(r.file_size_mb for r in results),
                "ok": sum(1 for r in results if r.status == "ok"),
                "warnings": sum(1 for r in results if r.status == "warning"),
                "errors": sum(1 for r in results if r.status == "error"),
            },
            "thresholds": DEFAULT_THRESHOLDS,
            "results": [r.to_dict() for r in results],
        }

        content = json.dumps(data, indent=2, ensure_ascii=False)

        if output_path:
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(content)

        return content

    else:
        raise ValueError(f"Unknown format: {format}")


def print_summary(results: list[MeshQCResult]):
    """Affiche un résumé des résultats."""
    if not results:
        print("No results")
        return

    total_triangles = sum(r.n_triangles for r in results)
    total_size = sum(r.file_size_mb for r in results)
    n_ok = sum(1 for r in results if r.status == "ok")
    n_warn = sum(1 for r in results if r.status == "warning")
    n_err = sum(1 for r in results if r.status == "error")

    print("\n" + "=" * 60)
    print("QC SUMMARY")
    print("=" * 60)
    print(f"Files analyzed:    {len(results)}")
    print(f"Total triangles:   {total_triangles:,}")
    print(f"Total size:        {total_size:.1f} MB")
    print()
    print(f"Status:  ✓ OK: {n_ok}  |  ⚠ Warnings: {n_warn}  |  ✗ Errors: {n_err}")
    print("=" * 60)

    # Tableau récapitulatif
    print(f"\n{'File':<30} {'Triangles':>12} {'Size MB':>10} {'Components':>12} {'Status':>10}")
    print("-" * 80)

    for r in results:
        status_icon = {"ok": "✓", "warning": "⚠", "error": "✗"}.get(r.status, "?")
        print(
            f"{r.filename:<30} {r.n_triangles:>12,} {r.file_size_mb:>10.2f} "
            f"{r.n_components:>12} {status_icon:>10}"
        )

    # Budget Quest
    print("\n" + "-" * 60)
    print("Quest Budget Check:")
    if total_triangles > DEFAULT_THRESHOLDS["max_triangles_total"]:
        print(f"  ⚠ Total triangles ({total_triangles:,}) exceeds budget "
              f"({DEFAULT_THRESHOLDS['max_triangles_total']:,})")
    else:
        print(f"  ✓ Total triangles ({total_triangles:,}) within budget "
              f"({DEFAULT_THRESHOLDS['max_triangles_total']:,})")

    if total_size > DEFAULT_THRESHOLDS["max_total_size_mb"]:
        print(f"  ⚠ Total size ({total_size:.1f}MB) exceeds budget "
              f"({DEFAULT_THRESHOLDS['max_total_size_mb']}MB)")
    else:
        print(f"  ✓ Total size ({total_size:.1f}MB) within budget "
              f"({DEFAULT_THRESHOLDS['max_total_size_mb']}MB)")


def main():
    """Point d'entrée CLI."""
    parser = argparse.ArgumentParser(
        description="Quality control for exported meshes",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--input", "-i",
        required=True,
        help="Input directory or mesh file",
    )
    parser.add_argument(
        "--report", "-r",
        default=None,
        help="Output report file (CSV or JSON based on extension)",
    )
    parser.add_argument(
        "--format", "-f",
        choices=["csv", "json"],
        default=None,
        help="Report format (auto-detected from extension if not specified)",
    )
    parser.add_argument(
        "--max-triangles",
        type=int,
        default=DEFAULT_THRESHOLDS["max_triangles_per_mesh"],
        help=f"Max triangles per mesh (default: {DEFAULT_THRESHOLDS['max_triangles_per_mesh']:,})",
    )
    parser.add_argument(
        "--max-total",
        type=int,
        default=DEFAULT_THRESHOLDS["max_triangles_total"],
        help=f"Max total triangles (default: {DEFAULT_THRESHOLDS['max_triangles_total']:,})",
    )
    parser.add_argument(
        "--quiet", "-q",
        action="store_true",
        help="Suppress summary output",
    )

    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        logger.error(f"Input not found: {input_path}")
        sys.exit(1)

    # Thresholds personnalisés
    thresholds = DEFAULT_THRESHOLDS.copy()
    thresholds["max_triangles_per_mesh"] = args.max_triangles
    thresholds["max_triangles_total"] = args.max_total

    # Exécuter QC
    results = run_qc(input_path, thresholds)

    if not results:
        logger.warning("No meshes analyzed")
        sys.exit(0)

    # Générer rapport
    if args.report:
        report_path = Path(args.report)
        # Détecter le format
        if args.format:
            report_format = args.format
        elif report_path.suffix.lower() == ".json":
            report_format = "json"
        else:
            report_format = "csv"

        generate_report(results, report_path, report_format)
        logger.info(f"Report saved: {report_path}")

    # Afficher résumé
    if not args.quiet:
        print_summary(results)

    # Code de sortie
    n_errors = sum(1 for r in results if r.status == "error")
    if n_errors > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
