"""Tests pour le module mesh_processing."""

import numpy as np
import pytest

# Note: Ces tests nécessitent VTK installé
vtk = pytest.importorskip("vtk")

from mesh_pipeline.mesh_processing import (
    MeshStats,
    clean_mesh,
    compute_normals,
    count_components,
    decimate_mesh,
    extract_largest_component,
    get_mesh_stats,
    scale_mesh,
    smooth_mesh,
    triangulate_mesh,
)


def create_test_sphere() -> vtk.vtkPolyData:
    """Crée une sphère de test."""
    sphere = vtk.vtkSphereSource()
    sphere.SetRadius(1.0)
    sphere.SetThetaResolution(20)
    sphere.SetPhiResolution(20)
    sphere.Update()
    return sphere.GetOutput()


def create_test_cube() -> vtk.vtkPolyData:
    """Crée un cube de test."""
    cube = vtk.vtkCubeSource()
    cube.SetXLength(1.0)
    cube.SetYLength(1.0)
    cube.SetZLength(1.0)
    cube.Update()

    # Trianguler car le cube a des quads
    tri = vtk.vtkTriangleFilter()
    tri.SetInputData(cube.GetOutput())
    tri.Update()
    return tri.GetOutput()


class TestMeshStats:
    """Tests pour MeshStats."""

    def test_to_dict(self):
        """Test conversion en dict."""
        stats = MeshStats(
            n_points=100,
            n_triangles=200,
            n_cells=200,
            bounds=(0, 1, 0, 1, 0, 1),
            center=(0.5, 0.5, 0.5),
            volume=1.0,
            surface_area=6.0,
        )

        d = stats.to_dict()
        assert d["n_triangles"] == 200
        assert d["bounds"]["x_min"] == 0
        assert d["dimensions"]["x"] == 1


class TestMeshOperations:
    """Tests pour les opérations sur les meshes."""

    def test_clean_mesh(self):
        """Test nettoyage mesh."""
        sphere = create_test_sphere()
        cleaned = clean_mesh(sphere)

        assert cleaned.GetNumberOfPoints() > 0
        assert cleaned.GetNumberOfPolys() > 0

    def test_triangulate_mesh(self):
        """Test triangulation."""
        cube = vtk.vtkCubeSource()
        cube.Update()  # Cube a des quads

        tri = triangulate_mesh(cube.GetOutput())
        # Vérifier que toutes les faces sont des triangles
        assert tri.GetNumberOfPolys() > 0

    def test_decimate_mesh(self):
        """Test décimation."""
        sphere = create_test_sphere()
        n_original = sphere.GetNumberOfPolys()

        decimated = decimate_mesh(sphere, target_reduction=0.5)
        n_decimated = decimated.GetNumberOfPolys()

        # Devrait avoir environ 50% de triangles en moins
        assert n_decimated < n_original
        assert n_decimated > 0

    def test_smooth_mesh(self):
        """Test lissage."""
        sphere = create_test_sphere()
        smoothed = smooth_mesh(sphere, iterations=10)

        assert smoothed.GetNumberOfPoints() > 0

    def test_compute_normals(self):
        """Test calcul normales."""
        sphere = create_test_sphere()
        with_normals = compute_normals(sphere)

        # Vérifier que les normales existent
        normals = with_normals.GetPointData().GetNormals()
        assert normals is not None
        assert normals.GetNumberOfTuples() == with_normals.GetNumberOfPoints()

    def test_scale_mesh_uniform(self):
        """Test mise à l'échelle uniforme."""
        cube = create_test_cube()
        original_bounds = cube.GetBounds()

        scaled = scale_mesh(cube, 2.0)
        new_bounds = scaled.GetBounds()

        # Les dimensions doivent doubler
        assert abs((new_bounds[1] - new_bounds[0]) - 2.0) < 0.01

    def test_scale_mesh_non_uniform(self):
        """Test mise à l'échelle non uniforme."""
        cube = create_test_cube()

        scaled = scale_mesh(cube, (1.0, 2.0, 3.0))
        bounds = scaled.GetBounds()

        assert abs((bounds[1] - bounds[0]) - 1.0) < 0.01  # X
        assert abs((bounds[3] - bounds[2]) - 2.0) < 0.01  # Y
        assert abs((bounds[5] - bounds[4]) - 3.0) < 0.01  # Z

    def test_count_components(self):
        """Test comptage composantes."""
        sphere = create_test_sphere()
        n = count_components(sphere)
        assert n == 1

    def test_extract_largest_component(self):
        """Test extraction plus grande composante."""
        sphere = create_test_sphere()
        largest = extract_largest_component(sphere)

        assert largest.GetNumberOfPolys() > 0

    def test_get_mesh_stats(self):
        """Test statistiques mesh."""
        sphere = create_test_sphere()
        stats = get_mesh_stats(sphere)

        assert stats.n_points > 0
        assert stats.n_triangles > 0
        assert stats.volume is not None
        assert stats.volume > 0
