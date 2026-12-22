"""JSON-schema validation helpers for Compositor configuration files."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import jsonschema

from harmony_compositor_service.exceptions import ConfigurationError


def _load_schema(schema_file: str | Path) -> dict[str, Any]:
    try:
        with open(schema_file, "r", encoding="utf-8") as stream:
            schema = json.load(stream)
    except Exception as exc:
        raise ConfigurationError(f"Error loading schema: {exc}") from exc

    if not isinstance(schema, dict):
        raise ConfigurationError("Configuration schema must contain a JSON object.")
    return schema


def _validate_netcdf_semantics(config: dict[str, Any]) -> None:
    clip = config["processing"]["clip"]
    if float(clip["min"]) >= float(clip["max"]):
        raise ConfigurationError(
            "Configuration validation error at 'processing/clip': min must be < max."
        )

    channel_names = [channel["name"] for channel in config["channels"]]
    if len(channel_names) != len(set(channel_names)):
        raise ConfigurationError(
            "Configuration validation error at 'channels': channel names must be unique."
        )

    channel_order = config["output"]["channel_order"]
    if set(channel_order) != set(channel_names):
        raise ConfigurationError(
            "Configuration validation error at 'output/channel_order': values must "
            "match the configured channel names exactly."
        )

    display = config["output"]["display_range"]
    if float(display["min"]) >= float(display["max"]):
        raise ConfigurationError(
            "Configuration validation error at 'output/display_range': min must be < max."
        )

    input_variable = "/" + config["input"]["variable"].strip("/")
    output_variable = "/" + config["output"]["variable"].strip("/")
    if input_variable != output_variable:
        raise ConfigurationError(
            "Configuration validation error at 'output/variable': for preserve_structure "
            "output, the target variable must match input.variable exactly."
        )

    if config["output"]["channel_dimension"] == config["input"]["band_dimension"]:
        raise ConfigurationError(
            "Configuration validation error at 'output/channel_dimension': use a new "
            "dimension name so the original source Band dimension can be preserved for "
            "other variables."
        )


def _validate_raster_pair_semantics(config: dict[str, Any]) -> None:
    channel_names = [channel["name"] for channel in config["channels"]]
    if len(channel_names) != len(set(channel_names)):
        raise ConfigurationError(
            "Configuration validation error at 'channels': channel names must be unique."
        )

    channel_order = config["output"]["channel_order"]
    if channel_order != ["red", "green", "blue", "alpha"]:
        raise ConfigurationError(
            "Configuration validation error at 'output/channel_order': OPERA raster-pair "
            "output must be ['red', 'green', 'blue', 'alpha'] to match the existing service."
        )

    source_by_name = {channel["name"]: channel["source"] for channel in config["channels"]}
    expected = {
        "red": "co_pol",
        "green": "cross_pol",
        "blue": "co_pol",
        "alpha": "valid_both",
    }
    if source_by_name != expected:
        raise ConfigurationError(
            "Configuration validation error at 'channels': OPERA channel mapping must be "
            "red=co_pol, green=cross_pol, blue=co_pol, alpha=valid_both."
        )

    for key in ("co_pol_range", "cross_pol_range"):
        low, high = config["processing"][key]
        if float(low) >= float(high):
            raise ConfigurationError(
                f"Configuration validation error at 'processing/{key}': min must be < max."
            )

    if config["output"]["variable"].strip("/") == "":
        raise ConfigurationError(
            "Configuration validation error at 'output/variable': value must not be empty."
        )
    if config["output"]["channel_dimension"] in {"x", "y"}:
        raise ConfigurationError(
            "Configuration validation error at 'output/channel_dimension': use a non-spatial "
            "dimension name such as 'rgba_band'."
        )


def _validate_semantics(config: dict[str, Any]) -> None:
    input_type = config["input"].get("type")
    if input_type == "raster_pair":
        _validate_raster_pair_semantics(config)
    else:
        _validate_netcdf_semantics(config)


def validate_config(config: dict[str, Any], schema_file: str | Path) -> dict[str, Any]:
    schema = _load_schema(schema_file)
    try:
        jsonschema.validate(instance=config, schema=schema)
    except jsonschema.ValidationError as exc:
        location = "/".join(str(part) for part in exc.absolute_path)
        suffix = f" at '{location}'" if location else ""
        raise ConfigurationError(f"Configuration validation error{suffix}: {exc.message}") from exc
    except jsonschema.SchemaError as exc:
        raise ConfigurationError(f"Invalid configuration schema: {exc.message}") from exc

    _validate_semantics(config)
    return config


def load_and_validate_config(config_file: str | Path, schema_file: str | Path) -> dict[str, Any]:
    try:
        with open(config_file, "r", encoding="utf-8") as stream:
            config = json.load(stream)
    except Exception as exc:
        raise ConfigurationError(f"Error loading configuration: {exc}") from exc

    if not isinstance(config, dict):
        raise ConfigurationError("Configuration must contain a JSON object.")
    return validate_config(config, schema_file)
