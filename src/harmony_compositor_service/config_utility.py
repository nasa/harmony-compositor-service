"""Resolve checked-in Compositor configuration by Harmony collection.

Compositor recipes are packaged with the service and selected from a small
collection registry.  Runtime configuration does not depend on UMM-Var
RelatedURL metadata.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from harmony_compositor_service.config_validator import load_and_validate_config
from harmony_compositor_service.exceptions import ConfigurationError

DEFAULT_REGISTRY_FILE = "collection_configs.json"


def _load_registry(registry_file: str | Path) -> dict[str, Any]:
    """Load and minimally validate the collection-to-config registry."""
    path = Path(registry_file)
    try:
        registry = json.loads(path.read_text())
    except OSError as exc:
        raise ConfigurationError(
            f"Unable to read Compositor collection registry {path}: {exc}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ConfigurationError(
            f"Compositor collection registry {path} is not valid JSON: {exc}"
        ) from exc

    collections = registry.get("collections")
    if not isinstance(collections, list):
        raise ConfigurationError(
            f"Compositor collection registry {path} must contain a 'collections' array."
        )
    return registry


def get_collection_config(
    *,
    collection_id: str | None,
    collection_short_name: str | None,
    config_dir: str | Path,
    schema_file: str | Path,
    registry_file: str | Path | None = None,
) -> tuple[dict[str, Any], str]:
    """Return the checked-in config registered for a Harmony collection.

    ``concept_id`` is preferred because it uniquely identifies the collection.
    ``short_name`` is retained as a practical fallback for local/testing
    messages where the concept ID may not be available.
    """
    config_dir = Path(config_dir)
    registry_path = (
        Path(registry_file) if registry_file is not None else config_dir / DEFAULT_REGISTRY_FILE
    )
    registry = _load_registry(registry_path)

    collection_id = str(collection_id or "")
    collection_short_name = str(collection_short_name or "")

    match = None
    if collection_id:
        match = next(
            (
                entry
                for entry in registry["collections"]
                if str(entry.get("concept_id", "")) == collection_id
            ),
            None,
        )

    if match is None and collection_short_name:
        match = next(
            (
                entry
                for entry in registry["collections"]
                if str(entry.get("short_name", "")) == collection_short_name
            ),
            None,
        )

    if match is None:
        identity = collection_id or collection_short_name or "<unknown>"
        raise ConfigurationError(
            f"No Compositor configuration is registered for collection '{identity}'."
        )

    config_name = match.get("config")
    if not config_name:
        raise ConfigurationError(
            "Registered Compositor collection entry is missing its config filename."
        )

    config_path = config_dir / str(config_name)
    if not config_path.is_file():
        raise ConfigurationError(
            f"Registered Compositor configuration does not exist: {config_path}"
        )

    return load_and_validate_config(config_path, schema_file), str(config_path)


# Backward-compatible alias for callers/tests that used the earlier helper name.
def get_local_collection_config(
    collection_short_name: str,
    config_dir: str | Path,
    schema_file: str | Path,
) -> tuple[dict[str, Any], str]:
    """Return a checked-in config by collection short name."""
    return get_collection_config(
        collection_id=None,
        collection_short_name=collection_short_name,
        config_dir=config_dir,
        schema_file=schema_file,
    )
