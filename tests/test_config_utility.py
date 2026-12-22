from pathlib import Path

import pytest

from harmony_compositor_service.config_utility import get_collection_config
from harmony_compositor_service.exceptions import ConfigurationError

ROOT = Path(__file__).parents[1]
CONFIG_DIR = ROOT / "config"
SCHEMA = CONFIG_DIR / "config_schema.json"


def test_collection_config_prefers_concept_id():
    config, location = get_collection_config(
        collection_id="C1259974840-ASF",
        collection_short_name="WRONG_SHORT_NAME",
        config_dir=CONFIG_DIR,
        schema_file=SCHEMA,
    )
    assert config["metadata"]["mission"] == "OPERA"
    assert config["input"]["type"] == "raster_pair"
    assert location.endswith("opera_rtc_s1_dual_pol_compositor_config.json")


def test_collection_config_supports_short_name_fallback():
    config, location = get_collection_config(
        collection_id=None,
        collection_short_name="OPERA_L2_RTC-S1_V1",
        config_dir=CONFIG_DIR,
        schema_file=SCHEMA,
    )
    assert config["metadata"]["mission"] == "OPERA"
    assert location.endswith("opera_rtc_s1_dual_pol_compositor_config.json")


def test_unregistered_collection_fails_clearly():
    with pytest.raises(
        ConfigurationError,
        match="No Compositor configuration is registered",
    ):
        get_collection_config(
            collection_id="C0000000000-TEST",
            collection_short_name="NOT_REGISTERED",
            config_dir=CONFIG_DIR,
            schema_file=SCHEMA,
        )


def test_registered_config_must_exist(tmp_path):
    registry = tmp_path / "collection_configs.json"
    registry.write_text(
        """{
          "collections": [
            {
              "concept_id": "C1-TEST",
              "short_name": "TEST",
              "config": "missing.json"
            }
          ]
        }"""
    )

    with pytest.raises(
        ConfigurationError,
        match="Registered Compositor configuration does not exist",
    ):
        get_collection_config(
            collection_id="C1-TEST",
            collection_short_name="TEST",
            config_dir=tmp_path,
            schema_file=SCHEMA,
            registry_file=registry,
        )


def test_misr_collection_config_by_concept_id():
    config, location = get_collection_config(
        collection_id="C1262098108-LARC_CLOUD",
        collection_short_name="MIL3MLSN",
        config_dir=CONFIG_DIR,
        schema_file=SCHEMA,
    )
    assert config["metadata"]["mission"] == "MISR"
    assert config["input"]["variable"] == "/Land_Parameter_Average/DHR"
    assert location.endswith("misr_dhr_natural_color_compositor_config.json")


def test_misr_collection_config_by_short_name():
    config, location = get_collection_config(
        collection_id=None,
        collection_short_name="MIL3MLSN",
        config_dir=CONFIG_DIR,
        schema_file=SCHEMA,
    )
    assert config["metadata"]["mission"] == "MISR"
    assert location.endswith("misr_dhr_natural_color_compositor_config.json")
