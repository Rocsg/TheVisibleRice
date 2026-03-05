"""
Export de meshes vers différents formats (OBJ, PLY).
"""

from pathlib import Path

try:
    import vtk
except ImportError as e:
    raise ImportError("VTK is required. Install with: pip install vtk") from e


def export_obj(
    poly_data: vtk.vtkPolyData,
    output_path: str | Path,
) -> Path:
    """
    Exporte un mesh au format OBJ.

    Args:
        poly_data: Mesh à exporter
        output_path: Chemin de sortie (.obj)

    Returns:
        Chemin du fichier créé
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    writer = vtk.vtkOBJWriter()
    writer.SetInputData(poly_data)
    writer.SetFileName(str(output_path))
    writer.Write()

    return output_path


def export_ply(
    poly_data: vtk.vtkPolyData,
    output_path: str | Path,
    binary: bool = True,
    color: tuple[int, int, int] | None = None,
) -> Path:
    """
    Exporte un mesh au format PLY.

    Args:
        poly_data: Mesh à exporter
        output_path: Chemin de sortie (.ply)
        binary: Format binaire (plus compact)
        color: Couleur RGB optionnelle (0-255)

    Returns:
        Chemin du fichier créé
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Ajouter couleur si spécifiée
    if color is not None:
        poly_data = _add_color_to_mesh(poly_data, color)

    writer = vtk.vtkPLYWriter()
    writer.SetInputData(poly_data)
    writer.SetFileName(str(output_path))

    if binary:
        writer.SetFileTypeToBinary()
    else:
        writer.SetFileTypeToASCII()

    # Si le mesh a des couleurs, les inclure
    if poly_data.GetPointData().GetScalars() is not None:
        writer.SetArrayName("Colors")
        writer.SetColorModeToDefault()

    writer.Write()

    return output_path


def export_stl(
    poly_data: vtk.vtkPolyData,
    output_path: str | Path,
    binary: bool = True,
) -> Path:
    """
    Exporte un mesh au format STL.

    Args:
        poly_data: Mesh à exporter
        output_path: Chemin de sortie (.stl)
        binary: Format binaire (plus compact)

    Returns:
        Chemin du fichier créé
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    writer = vtk.vtkSTLWriter()
    writer.SetInputData(poly_data)
    writer.SetFileName(str(output_path))

    if binary:
        writer.SetFileTypeToBinary()
    else:
        writer.SetFileTypeToASCII()

    writer.Write()

    return output_path


def _add_color_to_mesh(
    poly_data: vtk.vtkPolyData, color: tuple[int, int, int]
) -> vtk.vtkPolyData:
    """
    Ajoute une couleur uniforme à un mesh.

    Args:
        poly_data: Mesh d'entrée
        color: Couleur RGB (0-255)

    Returns:
        Mesh avec couleur
    """
    colors = vtk.vtkUnsignedCharArray()
    colors.SetNumberOfComponents(3)
    colors.SetName("Colors")

    n_points = poly_data.GetNumberOfPoints()
    for _ in range(n_points):
        colors.InsertNextTuple3(color[0], color[1], color[2])

    output = vtk.vtkPolyData()
    output.DeepCopy(poly_data)
    output.GetPointData().SetScalars(colors)

    return output


def load_mesh(path: str | Path) -> vtk.vtkPolyData:
    """
    Charge un mesh depuis un fichier (OBJ, PLY, STL).

    Args:
        path: Chemin vers le fichier mesh

    Returns:
        vtkPolyData

    Raises:
        FileNotFoundError: Si le fichier n'existe pas
        ValueError: Si le format n'est pas supporté
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Mesh file not found: {path}")

    suffix = path.suffix.lower()

    if suffix == ".obj":
        reader = vtk.vtkOBJReader()
    elif suffix == ".ply":
        reader = vtk.vtkPLYReader()
    elif suffix == ".stl":
        reader = vtk.vtkSTLReader()
    else:
        raise ValueError(
            f"Unsupported mesh format: {suffix}. Supported: .obj, .ply, .stl"
        )

    reader.SetFileName(str(path))
    reader.Update()

    return reader.GetOutput()
