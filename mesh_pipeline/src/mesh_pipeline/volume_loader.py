"""
Utilitaires pour chargement de volumes 3D (micro-CT).
Supporte: MHA, NIfTI (.nii, .nii.gz), TIFF stacks
"""

from pathlib import Path
from typing import Any

import numpy as np

try:
    import vtk
    from vtk.util.numpy_support import vtk_to_numpy
except ImportError as e:
    raise ImportError("VTK is required. Install with: pip install vtk") from e


def load_volume(path: str | Path) -> tuple[vtk.vtkImageData, dict[str, Any]]:
    """
    Charge un volume 3D depuis un fichier.

    Args:
        path: Chemin vers le fichier volume

    Returns:
        Tuple (vtkImageData, metadata_dict)

    Raises:
        FileNotFoundError: Si le fichier n'existe pas
        ValueError: Si le format n'est pas supporté
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Volume file not found: {path}")

    suffix = path.suffix.lower()
    suffixes = "".join(path.suffixes).lower()

    # Déterminer le reader approprié
    if suffix in (".mha", ".mhd"):
        reader = vtk.vtkMetaImageReader()
        reader.SetFileName(str(path))
    elif suffix == ".nii" or suffixes == ".nii.gz":
        reader = vtk.vtkNIFTIImageReader()
        reader.SetFileName(str(path))
    elif suffix in (".tif", ".tiff"):
        # Pour les TIFF stacks, on doit vérifier si c'est un fichier ou un dossier
        if path.is_dir():
            return _load_tiff_stack_from_dir(path)
        else:
            # TIFF unique ou multi-page
            reader = vtk.vtkTIFFReader()
            reader.SetFileName(str(path))
    else:
        raise ValueError(
            f"Unsupported volume format: {suffix}. "
            f"Supported: .mha, .mhd, .nii, .nii.gz, .tif, .tiff"
        )

    reader.Update()
    image_data = reader.GetOutput()

    # Extraire métadonnées
    spacing = image_data.GetSpacing()
    origin = image_data.GetOrigin()
    dimensions = image_data.GetDimensions()
    scalar_range = image_data.GetScalarRange()

    metadata = {
        "path": str(path),
        "format": suffix,
        "dimensions": list(dimensions),
        "spacing_mm": list(spacing),
        "origin_mm": list(origin),
        "scalar_range": list(scalar_range),
        "scalar_type": image_data.GetScalarTypeAsString(),
        "n_voxels": dimensions[0] * dimensions[1] * dimensions[2],
    }

    return image_data, metadata


def _load_tiff_stack_from_dir(dir_path: Path) -> tuple[vtk.vtkImageData, dict[str, Any]]:
    """
    Charge un stack TIFF depuis un dossier contenant des images 2D.

    Args:
        dir_path: Chemin vers le dossier

    Returns:
        Tuple (vtkImageData, metadata_dict)
    """
    # Trouver tous les fichiers TIFF
    tiff_files = sorted(dir_path.glob("*.tif")) + sorted(dir_path.glob("*.tiff"))
    if not tiff_files:
        raise ValueError(f"No TIFF files found in: {dir_path}")

    # Utiliser vtkTIFFReader avec un pattern
    reader = vtk.vtkTIFFReader()

    # Lire la première image pour les dimensions
    reader.SetFileName(str(tiff_files[0]))
    reader.Update()
    first_slice = reader.GetOutput()
    dims_2d = first_slice.GetDimensions()

    # Créer un volume 3D
    n_slices = len(tiff_files)
    volume = vtk.vtkImageData()
    volume.SetDimensions(dims_2d[0], dims_2d[1], n_slices)
    volume.SetSpacing(1.0, 1.0, 1.0)  # Spacing par défaut, à ajuster

    # Allouer le scalaire
    volume.AllocateScalars(first_slice.GetScalarType(), 1)

    # Charger slice par slice
    for i, tiff_file in enumerate(tiff_files):
        reader.SetFileName(str(tiff_file))
        reader.Update()
        slice_data = reader.GetOutput()

        # Copier les données
        slice_array = vtk_to_numpy(slice_data.GetPointData().GetScalars())
        volume_array = vtk_to_numpy(volume.GetPointData().GetScalars())

        # Calculer l'offset dans le volume
        slice_size = dims_2d[0] * dims_2d[1]
        start_idx = i * slice_size
        volume_array[start_idx : start_idx + slice_size] = slice_array.flatten()

    metadata = {
        "path": str(dir_path),
        "format": "tiff_stack",
        "dimensions": [dims_2d[0], dims_2d[1], n_slices],
        "spacing_mm": [1.0, 1.0, 1.0],
        "origin_mm": [0.0, 0.0, 0.0],
        "scalar_range": list(volume.GetScalarRange()),
        "scalar_type": volume.GetScalarTypeAsString(),
        "n_voxels": dims_2d[0] * dims_2d[1] * n_slices,
        "n_files": n_slices,
    }

    return volume, metadata


def set_volume_spacing(
    image_data: vtk.vtkImageData, spacing_mm: list[float]
) -> vtk.vtkImageData:
    """
    Définit le spacing d'un volume (si non présent dans les métadonnées).

    Args:
        image_data: Volume VTK
        spacing_mm: Spacing [x, y, z] en mm

    Returns:
        Volume avec spacing mis à jour
    """
    if len(spacing_mm) != 3:
        raise ValueError(f"Spacing must have 3 components, got {len(spacing_mm)}")

    image_data.SetSpacing(spacing_mm[0], spacing_mm[1], spacing_mm[2])
    return image_data


def get_volume_stats(image_data: vtk.vtkImageData) -> dict[str, Any]:
    """
    Calcule des statistiques sur un volume.

    Args:
        image_data: Volume VTK

    Returns:
        Dictionnaire de statistiques
    """
    scalars = image_data.GetPointData().GetScalars()
    arr = vtk_to_numpy(scalars)

    return {
        "min": float(arr.min()),
        "max": float(arr.max()),
        "mean": float(arr.mean()),
        "std": float(arr.std()),
        "median": float(np.median(arr)),
        "non_zero_ratio": float(np.count_nonzero(arr) / arr.size),
    }


def apply_threshold(
    image_data: vtk.vtkImageData, lower: float, upper: float | None = None
) -> vtk.vtkImageData:
    """
    Applique un seuillage sur le volume.

    Args:
        image_data: Volume d'entrée
        lower: Seuil bas
        upper: Seuil haut (optionnel, utilise max si None)

    Returns:
        Volume seuillé
    """
    if upper is None:
        upper = image_data.GetScalarRange()[1]

    threshold = vtk.vtkImageThreshold()
    threshold.SetInputData(image_data)
    threshold.ThresholdBetween(lower, upper)
    threshold.SetInValue(1)
    threshold.SetOutValue(0)
    threshold.SetOutputScalarTypeToUnsignedChar()
    threshold.Update()

    return threshold.GetOutput()
