"""Tests pour le module de configuration."""

import tempfile
from pathlib import Path

import pytest

from mesh_pipeline.config import (
    InputConfig,
    LayerConfig,
    OutputConfig,
    PipelineConfig,
    ProcessingConfig,
    load_config,
    validate_config_file,
)


class TestLayerConfig:
    """Tests pour LayerConfig."""

    def test_valid_layer(self):
        """Test création layer valide."""
        layer = LayerConfig(
            name="test",
            iso_value=100,
            color=[0.5, 0.5, 0.5],
        )
        assert layer.name == "test"
        assert layer.iso_value == 100
        assert layer.opacity == 1.0

    def test_invalid_color(self):
        """Test couleur invalide."""
        with pytest.raises(ValueError, match="color"):
            LayerConfig(name="test", iso_value=100, color=[1.5, 0, 0])

    def test_invalid_opacity(self):
        """Test opacité invalide."""
        with pytest.raises(ValueError, match="opacity"):
            LayerConfig(name="test", iso_value=100, opacity=2.0)

    def test_empty_name(self):
        """Test nom vide."""
        with pytest.raises(ValueError, match="name"):
            LayerConfig(name="", iso_value=100)


class TestProcessingConfig:
    """Tests pour ProcessingConfig."""

    def test_defaults(self):
        """Test valeurs par défaut."""
        config = ProcessingConfig()
        assert config.decimation_target == 0.1
        assert config.smoothing is True

    def test_invalid_decimation(self):
        """Test decimation invalide."""
        with pytest.raises(ValueError, match="decimation_target"):
            ProcessingConfig(decimation_target=1.5)


class TestPipelineConfig:
    """Tests pour PipelineConfig."""

    def test_from_dict(self):
        """Test création depuis dict."""
        data = {
            "input": {"path": "/test/volume.mha", "type": "volume"},
            "layers": [
                {"name": "layer1", "iso_value": 100, "color": [1, 0, 0]},
            ],
        }

        config = PipelineConfig.from_dict(data)
        assert config.input.path == "/test/volume.mha"
        assert len(config.layers) == 1
        assert config.layers[0].name == "layer1"

    def test_no_layers(self):
        """Test sans layers."""
        data = {
            "input": {"path": "/test/volume.mha"},
            "layers": [],
        }

        with pytest.raises(ValueError, match="layer"):
            PipelineConfig.from_dict(data)

    def test_yaml_roundtrip(self):
        """Test sauvegarde/chargement YAML."""
        config = PipelineConfig(
            input=InputConfig(path="/test/volume.mha", type="volume"),
            layers=[LayerConfig(name="test", iso_value=100)],
            name="test_config",
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            yaml_path = Path(tmpdir) / "test.yaml"
            config.to_yaml(yaml_path)

            # Recharger
            loaded = load_config(yaml_path)
            assert loaded.name == "test_config"
            assert loaded.layers[0].name == "test"


class TestValidateConfigFile:
    """Tests pour validate_config_file."""

    def test_valid_file(self):
        """Test fichier valide."""
        yaml_content = """
input:
  path: /test/volume.mha
  type: volume
layers:
  - name: test
    iso_value: 100
    color: [1, 0, 0]
"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yaml_path = Path(tmpdir) / "test.yaml"
            yaml_path.write_text(yaml_content)

            is_valid, msg = validate_config_file(yaml_path)
            assert is_valid
            assert "valid" in msg.lower()

    def test_missing_file(self):
        """Test fichier manquant."""
        is_valid, msg = validate_config_file("/nonexistent/path.yaml")
        assert not is_valid
        assert "not found" in msg.lower()

    def test_invalid_yaml(self):
        """Test YAML malformé."""
        with tempfile.TemporaryDirectory() as tmpdir:
            yaml_path = Path(tmpdir) / "bad.yaml"
            yaml_path.write_text("invalid: yaml: content: [")

            is_valid, msg = validate_config_file(yaml_path)
            assert not is_valid
