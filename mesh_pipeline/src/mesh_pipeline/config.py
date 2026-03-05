"""
Configuration loader et validation pour le pipeline mesh.
Charge et valide les fichiers YAML de configuration des datasets.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class LayerConfig:
    """Configuration d'une couche anatomique."""

    name: str
    iso_value: float
    color: list[float] = field(default_factory=lambda: [0.8, 0.8, 0.8])
    opacity: float = 1.0
    decimation_target: float | None = None  # Override global si spécifié
    smoothing: bool | None = None  # Override global si spécifié

    def __post_init__(self):
        """Validation des valeurs."""
        if not self.name:
            raise ValueError("Layer name cannot be empty")
        if not isinstance(self.iso_value, (int, float)):
            raise ValueError(f"iso_value must be numeric, got {type(self.iso_value)}")
        if len(self.color) != 3:
            raise ValueError(f"color must have 3 components (RGB), got {len(self.color)}")
        for c in self.color:
            if not 0 <= c <= 1:
                raise ValueError(f"color components must be in [0, 1], got {c}")
        if not 0 <= self.opacity <= 1:
            raise ValueError(f"opacity must be in [0, 1], got {self.opacity}")
        if self.decimation_target is not None and not 0 < self.decimation_target <= 1:
            raise ValueError(
                f"decimation_target must be in (0, 1], got {self.decimation_target}"
            )


@dataclass
class InputConfig:
    """Configuration des données d'entrée."""

    path: str
    type: str = "volume"  # 'volume' ou 'mesh'
    voxel_size_mm: list[float] | None = None  # [x, y, z] si non dans métadonnées

    def __post_init__(self):
        """Validation des valeurs."""
        if not self.path:
            raise ValueError("Input path cannot be empty")
        if self.type not in ("volume", "mesh"):
            raise ValueError(f"Input type must be 'volume' or 'mesh', got {self.type}")
        if self.voxel_size_mm is not None:
            if len(self.voxel_size_mm) != 3:
                raise ValueError(
                    f"voxel_size_mm must have 3 components, got {len(self.voxel_size_mm)}"
                )
            for v in self.voxel_size_mm:
                if v <= 0:
                    raise ValueError(f"voxel_size_mm must be positive, got {v}")


@dataclass
class ProcessingConfig:
    """Configuration du traitement mesh."""

    decimation_target: float = 0.1  # Ratio cible (0.1 = 10% des triangles conservés)
    decimation_method: str = "quadric"  # 'quadric' ou 'decimate_pro'
    smoothing: bool = True
    smoothing_iterations: int = 20
    smoothing_pass_band: float = 0.1
    clean_mesh: bool = True
    compute_normals: bool = True
    normals_splitting: bool = False  # Split sharp edges
    normals_consistency: bool = True  # Consistent orientation
    fill_holes: bool = False
    largest_component_only: bool = False

    def __post_init__(self):
        """Validation des valeurs."""
        if not 0 < self.decimation_target <= 1:
            raise ValueError(
                f"decimation_target must be in (0, 1], got {self.decimation_target}"
            )
        if self.decimation_method not in ("quadric", "decimate_pro"):
            raise ValueError(
                f"decimation_method must be 'quadric' or 'decimate_pro', "
                f"got {self.decimation_method}"
            )
        if self.smoothing_iterations < 0:
            raise ValueError(
                f"smoothing_iterations must be >= 0, got {self.smoothing_iterations}"
            )
        if not 0 < self.smoothing_pass_band <= 2:
            raise ValueError(
                f"smoothing_pass_band must be in (0, 2], got {self.smoothing_pass_band}"
            )


@dataclass
class OutputConfig:
    """Configuration de sortie."""

    scale_mm: float = 1.0  # Facteur d'échelle pour export
    format: str = "glb"  # 'glb', 'obj', 'ply'
    export_intermediate: bool = True  # Exporter aussi OBJ/PLY avant GLB
    lod_levels: list[float] | None = None  # Ex: [1.0, 0.5, 0.25] pour LOD0, LOD1, LOD2
    combine_layers: bool = False  # Combiner toutes les couches en un seul GLB
    metadata_json: bool = True  # Générer un fichier de métadonnées

    def __post_init__(self):
        """Validation des valeurs."""
        if self.scale_mm <= 0:
            raise ValueError(f"scale_mm must be positive, got {self.scale_mm}")
        if self.format not in ("glb", "gltf", "obj", "ply"):
            raise ValueError(
                f"format must be 'glb', 'gltf', 'obj', or 'ply', got {self.format}"
            )
        if self.lod_levels is not None:
            for level in self.lod_levels:
                if not 0 < level <= 1:
                    raise ValueError(f"LOD levels must be in (0, 1], got {level}")


@dataclass
class PipelineConfig:
    """Configuration complète du pipeline."""

    input: InputConfig
    layers: list[LayerConfig]
    processing: ProcessingConfig = field(default_factory=ProcessingConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    name: str = ""  # Nom du dataset (auto depuis fichier si vide)

    def __post_init__(self):
        """Validation globale."""
        if not self.layers:
            raise ValueError("At least one layer must be defined")

    @classmethod
    def from_dict(cls, data: dict[str, Any], config_path: Path | None = None) -> "PipelineConfig":
        """
        Crée une configuration à partir d'un dictionnaire.

        Args:
            data: Dictionnaire de configuration
            config_path: Chemin du fichier config (pour résolution chemins relatifs)

        Returns:
            Instance de PipelineConfig
        """
        # Input
        input_data = data.get("input", {})
        if not input_data:
            raise ValueError("'input' section is required in config")

        # Résoudre chemin relatif si config_path fourni
        input_path = input_data.get("path", "")
        if config_path and input_path and not Path(input_path).is_absolute():
            input_path = str(config_path.parent / input_path)
            input_data["path"] = input_path

        input_config = InputConfig(**input_data)

        # Layers
        layers_data = data.get("layers", [])
        if not layers_data:
            raise ValueError("'layers' section is required in config")
        layers = [LayerConfig(**layer) for layer in layers_data]

        # Processing (optional, use defaults)
        processing_data = data.get("processing", {})
        processing_config = ProcessingConfig(**processing_data)

        # Output (optional, use defaults)
        output_data = data.get("output", {})
        output_config = OutputConfig(**output_data)

        # Name
        name = data.get("name", "")
        if not name and config_path:
            name = config_path.stem

        return cls(
            input=input_config,
            layers=layers,
            processing=processing_config,
            output=output_config,
            name=name,
        )

    @classmethod
    def from_yaml(cls, path: str | Path) -> "PipelineConfig":
        """
        Charge une configuration depuis un fichier YAML.

        Args:
            path: Chemin vers le fichier YAML

        Returns:
            Instance de PipelineConfig

        Raises:
            FileNotFoundError: Si le fichier n'existe pas
            ValueError: Si la configuration est invalide
            yaml.YAMLError: Si le YAML est malformé
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Config file not found: {path}")

        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        if not data:
            raise ValueError(f"Config file is empty: {path}")

        return cls.from_dict(data, config_path=path)

    def to_dict(self) -> dict[str, Any]:
        """Convertit la configuration en dictionnaire."""
        return {
            "name": self.name,
            "input": {
                "path": self.input.path,
                "type": self.input.type,
                "voxel_size_mm": self.input.voxel_size_mm,
            },
            "layers": [
                {
                    "name": layer.name,
                    "iso_value": layer.iso_value,
                    "color": layer.color,
                    "opacity": layer.opacity,
                    "decimation_target": layer.decimation_target,
                    "smoothing": layer.smoothing,
                }
                for layer in self.layers
            ],
            "processing": {
                "decimation_target": self.processing.decimation_target,
                "decimation_method": self.processing.decimation_method,
                "smoothing": self.processing.smoothing,
                "smoothing_iterations": self.processing.smoothing_iterations,
                "smoothing_pass_band": self.processing.smoothing_pass_band,
                "clean_mesh": self.processing.clean_mesh,
                "compute_normals": self.processing.compute_normals,
                "normals_splitting": self.processing.normals_splitting,
                "normals_consistency": self.processing.normals_consistency,
                "fill_holes": self.processing.fill_holes,
                "largest_component_only": self.processing.largest_component_only,
            },
            "output": {
                "scale_mm": self.output.scale_mm,
                "format": self.output.format,
                "export_intermediate": self.output.export_intermediate,
                "lod_levels": self.output.lod_levels,
                "combine_layers": self.output.combine_layers,
                "metadata_json": self.output.metadata_json,
            },
        }

    def to_yaml(self, path: str | Path) -> None:
        """Sauvegarde la configuration dans un fichier YAML."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            yaml.dump(self.to_dict(), f, default_flow_style=False, allow_unicode=True)


def load_config(path: str | Path) -> PipelineConfig:
    """
    Fonction utilitaire pour charger une configuration.

    Args:
        path: Chemin vers le fichier YAML

    Returns:
        Instance de PipelineConfig
    """
    return PipelineConfig.from_yaml(path)


def validate_config_file(path: str | Path) -> tuple[bool, str]:
    """
    Valide un fichier de configuration sans le charger complètement.

    Args:
        path: Chemin vers le fichier YAML

    Returns:
        Tuple (is_valid, message)
    """
    try:
        _ = load_config(path)
        return True, "Configuration is valid"
    except FileNotFoundError as e:
        return False, f"File not found: {e}"
    except yaml.YAMLError as e:
        return False, f"YAML parsing error: {e}"
    except ValueError as e:
        return False, f"Validation error: {e}"
    except Exception as e:
        return False, f"Unexpected error: {e}"
