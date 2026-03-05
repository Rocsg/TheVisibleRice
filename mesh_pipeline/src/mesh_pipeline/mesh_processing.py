"""
Extraction et traitement de meshes à partir de volumes 3D avec VTK.
Isosurface, nettoyage, décimation, normales.
"""

from dataclasses import dataclass
from typing import Any

import numpy as np

try:
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk
except ImportError as e:
    raise ImportError("VTK is required. Install with: pip install vtk") from e


@dataclass
class MeshStats:
    """Statistiques d'un mesh."""

    n_points: int
    n_triangles: int
    n_cells: int
    bounds: tuple[float, float, float, float, float, float]
    center: tuple[float, float, float]
    volume: float | None = None
    surface_area: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convertit en dictionnaire."""
        return {
            "n_points": self.n_points,
            "n_triangles": self.n_triangles,
            "n_cells": self.n_cells,
            "bounds": {
                "x_min": self.bounds[0],
                "x_max": self.bounds[1],
                "y_min": self.bounds[2],
                "y_max": self.bounds[3],
                "z_min": self.bounds[4],
                "z_max": self.bounds[5],
            },
            "center": {"x": self.center[0], "y": self.center[1], "z": self.center[2]},
            "dimensions": {
                "x": self.bounds[1] - self.bounds[0],
                "y": self.bounds[3] - self.bounds[2],
                "z": self.bounds[5] - self.bounds[4],
            },
            "volume": self.volume,
            "surface_area": self.surface_area,
        }


def extract_isosurface(
    image_data: vtk.vtkImageData,
    iso_value: float,
    method: str = "marching_cubes",
) -> vtk.vtkPolyData:
    """
    Extrait une isosurface d'un volume avec VTK.

    Args:
        image_data: Volume VTK
        iso_value: Valeur d'isosurface
        method: 'marching_cubes' (défaut) ou 'flying_edges'

    Returns:
        Mesh vtkPolyData
    """
    if method == "marching_cubes":
        extractor = vtk.vtkMarchingCubes()
    elif method == "flying_edges":
        extractor = vtk.vtkFlyingEdges3D()
    else:
        raise ValueError(f"Unknown method: {method}. Use 'marching_cubes' or 'flying_edges'")

    extractor.SetInputData(image_data)
    extractor.SetValue(0, iso_value)
    extractor.ComputeNormalsOn()
    extractor.ComputeGradientsOff()
    extractor.Update()

    return extractor.GetOutput()


def clean_mesh(poly_data: vtk.vtkPolyData) -> vtk.vtkPolyData:
    """
    Nettoie un mesh (supprime points dupliqués, cellules dégénérées).

    Args:
        poly_data: Mesh d'entrée

    Returns:
        Mesh nettoyé
    """
    cleaner = vtk.vtkCleanPolyData()
    cleaner.SetInputData(poly_data)
    cleaner.ConvertLinesToPointsOn()
    cleaner.ConvertPolysToLinesOn()
    cleaner.ConvertStripsToPolysOn()
    cleaner.PointMergingOn()
    cleaner.Update()

    return cleaner.GetOutput()


def triangulate_mesh(poly_data: vtk.vtkPolyData) -> vtk.vtkPolyData:
    """
    Convertit tous les polygones en triangles.

    Args:
        poly_data: Mesh d'entrée

    Returns:
        Mesh triangulé
    """
    triangulator = vtk.vtkTriangleFilter()
    triangulator.SetInputData(poly_data)
    triangulator.PassLinesOff()
    triangulator.PassVertsOff()
    triangulator.Update()

    return triangulator.GetOutput()


def decimate_mesh(
    poly_data: vtk.vtkPolyData,
    target_reduction: float,
    method: str = "quadric",
    preserve_topology: bool = True,
) -> vtk.vtkPolyData:
    """
    Décime un mesh pour réduire le nombre de triangles.

    Args:
        poly_data: Mesh d'entrée
        target_reduction: Fraction à supprimer (0.9 = garder 10%)
        method: 'quadric' ou 'decimate_pro'
        preserve_topology: Préserver la topologie

    Returns:
        Mesh décimé
    """
    if method == "quadric":
        decimator = vtk.vtkQuadricDecimation()
        decimator.SetInputData(poly_data)
        decimator.SetTargetReduction(target_reduction)
        # VolumePreservation améliore la qualité pour les formes fermées
        decimator.VolumePreservationOn()
    elif method == "decimate_pro":
        decimator = vtk.vtkDecimatePro()
        decimator.SetInputData(poly_data)
        decimator.SetTargetReduction(target_reduction)
        decimator.PreserveTopologyOn() if preserve_topology else decimator.PreserveTopologyOff()
        decimator.BoundaryVertexDeletionOff()
        decimator.SplittingOff()
    else:
        raise ValueError(f"Unknown method: {method}. Use 'quadric' or 'decimate_pro'")

    decimator.Update()
    return decimator.GetOutput()


def smooth_mesh(
    poly_data: vtk.vtkPolyData,
    iterations: int = 20,
    pass_band: float = 0.1,
    feature_edge_smoothing: bool = False,
    boundary_smoothing: bool = True,
) -> vtk.vtkPolyData:
    """
    Lisse un mesh avec le filtre Windowed Sinc.

    Args:
        poly_data: Mesh d'entrée
        iterations: Nombre d'itérations
        pass_band: Fréquence de coupure (0-2, plus petit = plus lisse)
        feature_edge_smoothing: Lisser les arêtes vives
        boundary_smoothing: Lisser les bords

    Returns:
        Mesh lissé
    """
    smoother = vtk.vtkWindowedSincPolyDataFilter()
    smoother.SetInputData(poly_data)
    smoother.SetNumberOfIterations(iterations)
    smoother.SetPassBand(pass_band)
    smoother.SetFeatureEdgeSmoothing(feature_edge_smoothing)
    smoother.SetBoundarySmoothing(boundary_smoothing)
    smoother.NonManifoldSmoothingOn()
    smoother.NormalizeCoordinatesOn()
    smoother.Update()

    return smoother.GetOutput()


def compute_normals(
    poly_data: vtk.vtkPolyData,
    splitting: bool = False,
    consistency: bool = True,
    auto_orient: bool = True,
    compute_point_normals: bool = True,
    compute_cell_normals: bool = True,
    feature_angle: float = 30.0,
) -> vtk.vtkPolyData:
    """
    Recalcule les normales d'un mesh.

    Args:
        poly_data: Mesh d'entrée
        splitting: Diviser aux arêtes vives
        consistency: Assurer une orientation cohérente
        auto_orient: Orienter automatiquement les normales vers l'extérieur
        compute_point_normals: Calculer les normales aux sommets
        compute_cell_normals: Calculer les normales aux faces
        feature_angle: Angle pour détection arêtes vives (si splitting)

    Returns:
        Mesh avec normales
    """
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(poly_data)
    normals.SetSplitting(splitting)
    normals.SetConsistency(consistency)
    normals.SetAutoOrientNormals(auto_orient)
    normals.SetComputePointNormals(compute_point_normals)
    normals.SetComputeCellNormals(compute_cell_normals)
    normals.SetFeatureAngle(feature_angle)
    normals.Update()

    return normals.GetOutput()


def fill_holes(poly_data: vtk.vtkPolyData, hole_size: float = 1000.0) -> vtk.vtkPolyData:
    """
    Remplit les trous dans un mesh.

    Args:
        poly_data: Mesh d'entrée
        hole_size: Taille maximale des trous à remplir

    Returns:
        Mesh avec trous remplis
    """
    filler = vtk.vtkFillHolesFilter()
    filler.SetInputData(poly_data)
    filler.SetHoleSize(hole_size)
    filler.Update()

    return filler.GetOutput()


def extract_largest_component(poly_data: vtk.vtkPolyData) -> vtk.vtkPolyData:
    """
    Extrait la plus grande composante connexe.

    Args:
        poly_data: Mesh d'entrée

    Returns:
        Plus grande composante
    """
    connectivity = vtk.vtkPolyDataConnectivityFilter()
    connectivity.SetInputData(poly_data)
    connectivity.SetExtractionModeToLargestRegion()
    connectivity.Update()

    return connectivity.GetOutput()


def count_components(poly_data: vtk.vtkPolyData) -> int:
    """
    Compte le nombre de composantes connexes.

    Args:
        poly_data: Mesh d'entrée

    Returns:
        Nombre de composantes
    """
    connectivity = vtk.vtkPolyDataConnectivityFilter()
    connectivity.SetInputData(poly_data)
    connectivity.SetExtractionModeToAllRegions()
    connectivity.ColorRegionsOn()
    connectivity.Update()

    return connectivity.GetNumberOfExtractedRegions()


def scale_mesh(
    poly_data: vtk.vtkPolyData, scale_factor: float | tuple[float, float, float]
) -> vtk.vtkPolyData:
    """
    Met à l'échelle un mesh.

    Args:
        poly_data: Mesh d'entrée
        scale_factor: Facteur unique ou (sx, sy, sz)

    Returns:
        Mesh mis à l'échelle
    """
    if isinstance(scale_factor, (int, float)):
        scale_factor = (scale_factor, scale_factor, scale_factor)

    transform = vtk.vtkTransform()
    transform.Scale(scale_factor[0], scale_factor[1], scale_factor[2])

    transformer = vtk.vtkTransformPolyDataFilter()
    transformer.SetInputData(poly_data)
    transformer.SetTransform(transform)
    transformer.Update()

    return transformer.GetOutput()


def get_mesh_stats(poly_data: vtk.vtkPolyData) -> MeshStats:
    """
    Calcule les statistiques d'un mesh.

    Args:
        poly_data: Mesh d'entrée

    Returns:
        MeshStats avec les statistiques
    """
    bounds = poly_data.GetBounds()
    center = poly_data.GetCenter()

    # Calcul volume et surface si mesh fermé
    volume = None
    surface_area = None

    try:
        mass_props = vtk.vtkMassProperties()
        mass_props.SetInputData(poly_data)
        mass_props.Update()
        volume = mass_props.GetVolume()
        surface_area = mass_props.GetSurfaceArea()
    except Exception:
        pass  # Mesh non fermé ou autre erreur

    return MeshStats(
        n_points=poly_data.GetNumberOfPoints(),
        n_triangles=poly_data.GetNumberOfPolys(),
        n_cells=poly_data.GetNumberOfCells(),
        bounds=bounds,
        center=center,
        volume=volume,
        surface_area=surface_area,
    )


def process_mesh_pipeline(
    poly_data: vtk.vtkPolyData,
    clean: bool = True,
    triangulate: bool = True,
    decimate: bool = True,
    decimation_target: float = 0.9,
    decimation_method: str = "quadric",
    smooth: bool = True,
    smoothing_iterations: int = 20,
    smoothing_pass_band: float = 0.1,
    compute_normals_flag: bool = True,
    normals_splitting: bool = False,
    normals_consistency: bool = True,
    fill_holes_flag: bool = False,
    largest_component_only: bool = False,
) -> vtk.vtkPolyData:
    """
    Pipeline complet de traitement d'un mesh.

    Args:
        poly_data: Mesh d'entrée
        clean: Nettoyer le mesh
        triangulate: Trianguler
        decimate: Décimer
        decimation_target: Fraction à supprimer
        decimation_method: Méthode de décimation
        smooth: Lisser
        smoothing_iterations: Itérations de lissage
        smoothing_pass_band: Fréquence de lissage
        compute_normals_flag: Recalculer les normales
        normals_splitting: Diviser aux arêtes vives
        normals_consistency: Orientation cohérente
        fill_holes_flag: Remplir les trous
        largest_component_only: Garder seulement la plus grande composante

    Returns:
        Mesh traité
    """
    mesh = poly_data

    if largest_component_only:
        mesh = extract_largest_component(mesh)

    if fill_holes_flag:
        mesh = fill_holes(mesh)

    if clean:
        mesh = clean_mesh(mesh)

    if triangulate:
        mesh = triangulate_mesh(mesh)

    if smooth:
        mesh = smooth_mesh(mesh, smoothing_iterations, smoothing_pass_band)

    if decimate:
        mesh = decimate_mesh(mesh, decimation_target, decimation_method)

    if compute_normals_flag:
        mesh = compute_normals(mesh, normals_splitting, normals_consistency)

    # Clean final
    if clean:
        mesh = clean_mesh(mesh)

    return mesh
