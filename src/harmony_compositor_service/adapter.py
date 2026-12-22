"""Harmony adapter for the configuration-driven Compositor Service."""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse, urlsplit, urlunsplit

import harmony_service_lib
from harmony_service_lib.util import download, stage
from pystac import Asset, Item

from harmony_compositor_service.adapter_utils import load_and_prepare_settings
from harmony_compositor_service.config_utility import get_collection_config
from harmony_compositor_service.core import process_product
from harmony_compositor_service.exceptions import CompositorError
from harmony_compositor_service.raster_pair import create_raster_pair_netcdf


def _service_root() -> Path:
    module_path = Path(__file__).resolve()
    candidates = [Path.cwd(), module_path.parent.parent, module_path.parent.parent.parent]
    for candidate in candidates:
        if (candidate / "config" / "settings.json").exists():
            return candidate
    raise CompositorError("Unable to locate Compositor service config directory.")


def _download_with_source_name(
    href: str,
    data_dir: Path,
    *,
    logger: Any,
    access_token: str | None,
) -> Path:
    """Download an asset and restore its original filename if Harmony prefixes it."""
    local_in = download(
        href,
        data_dir,
        logger=logger,
        access_token=access_token,
    )
    parsed = urlparse(href)
    original_name = Path(unquote(parsed.path)).name
    clean_name = re.sub(r"^\d+_", "", original_name)
    staged_input = data_dir / clean_name
    if Path(local_in).resolve() != staged_input.resolve():
        shutil.move(local_in, staged_input)
    return staged_input


def _href_path_endswith(href: str, suffix: str) -> bool:
    """Return True when the URL path (ignoring query parameters) ends with suffix."""
    return unquote(urlsplit(href).path).endswith(suffix)


def _asset_href_with_suffix(item: Item, suffix: str) -> str:
    """Return a matching asset href or derive an OPERA sibling asset URL.

    Query CMR can expose the OPERA RTC-S1 HDF5 granule as the STAC data asset
    without separately exposing the sibling VV/VH GeoTIFFs.  The production
    OPERA browse service consumes those GeoTIFFs from the same granule
    directory, so derive their URLs from the .h5 href when necessary.
    Query parameters (including Harmony's request UUID) are preserved.
    """
    for asset in item.assets.values():
        if _href_path_endswith(asset.href, suffix):
            return asset.href

    for asset in item.assets.values():
        parts = urlsplit(asset.href)
        decoded_path = unquote(parts.path)
        if decoded_path.endswith(".h5"):
            derived_path = decoded_path[:-3] + suffix
            return urlunsplit(
                (parts.scheme, parts.netloc, derived_path, parts.query, parts.fragment)
            )

    raise CompositorError(
        f"No {suffix} asset found for {item.id}, and no .h5 asset was available "
        "from which to derive the OPERA raster URL."
    )


def _source_collection_id(source: Any) -> str:
    """Return the collection concept ID from a Harmony source model or dictionary."""
    if isinstance(source, dict):
        return str(source.get("collection", "") or "")
    return str(getattr(source, "collection", "") or "")


def _source_short_name(source: Any) -> str:
    """Return the collection short name from a Harmony source model or dictionary."""
    if isinstance(source, dict):
        return str(source.get("shortName", "") or "")
    return str(getattr(source, "shortName", "") or "")


class CompositorAdapter(harmony_service_lib.BaseHarmonyAdapter):  # type: ignore[misc]
    """Run either NetCDF band composition (MISR) or raster-pair composition (OPERA)."""

    def process_item(self, item: Item, source: Any) -> Item:
        result = item.clone()
        result.assets = {}

        for asset_key, asset in item.assets.items():
            self.logger.info(
                "INPUT STAC ASSET key=%s href=%s roles=%s",
                asset_key,
                asset.href,
                asset.roles,
            )

        variables = source.process("variables") or []
        requested_variable = variables[0].name if variables else None
        if requested_variable:
            self.logger.info("Requested variable: %s", requested_variable)
        else:
            self.logger.info("No explicit variable was requested.")

        base = _service_root()
        settings = load_and_prepare_settings(base / "config" / "settings.json")
        schema_path = base / "config" / "config_schema.json"

        try:
            collection_id = _source_collection_id(source)
            collection_short_name = _source_short_name(source)

            config, config_location = get_collection_config(
                collection_id=collection_id,
                collection_short_name=collection_short_name,
                config_dir=base / "config",
                schema_file=schema_path,
            )
            self.logger.info(
                "Using registered Compositor configuration for collection %s (%s)",
                collection_short_name or "<unknown short name>",
                collection_id or "<unknown concept id>",
            )
            self.logger.info("Compositor configuration: %s", config_location)

            if config["input"].get("type") == "raster_pair":
                self._process_raster_pair(item, result, settings, config)
            else:
                self._process_netcdf(item, result, settings, config)
        except CompositorError as exc:
            self.logger.error(str(exc))
            raise

        return result

    def _process_netcdf(
        self,
        item: Item,
        result: Item,
        settings: dict[str, Any],
        config: dict[str, Any],
    ) -> None:
        asset = next(
            (candidate for candidate in item.assets.values() if "data" in (candidate.roles or [])),
            None,
        )
        if asset is None:
            raise CompositorError("No data asset found in Harmony item.")

        staged_input = _download_with_source_name(
            asset.href,
            Path(settings["data_dir"]),
            logger=self.logger,
            access_token=self.message.accessToken,
        )
        output_file = process_product(settings, config, staged_input.name)
        url = stage(
            output_file,
            output_file.name,
            "application/x-netcdf",
            location=self.message.stagingLocation,
            logger=self.logger,
        )
        result.assets["data"] = Asset(
            href=url,
            title=output_file.name,
            media_type="application/x-netcdf",
            roles=["data"],
        )

    def _process_raster_pair(
        self,
        item: Item,
        result: Item,
        settings: dict[str, Any],
        config: dict[str, Any],
    ) -> None:
        assets = config["input"]["assets"]
        co_href = _asset_href_with_suffix(item, assets["co_pol"]["suffix"])
        cross_href = _asset_href_with_suffix(item, assets["cross_pol"]["suffix"])

        self.logger.info("OPERA co-pol asset: %s", co_href)
        self.logger.info("OPERA cross-pol asset: %s", cross_href)

        data_dir = Path(settings["data_dir"])
        co_path = _download_with_source_name(
            co_href,
            data_dir,
            logger=self.logger,
            access_token=self.message.accessToken,
        )
        cross_path = _download_with_source_name(
            cross_href,
            data_dir,
            logger=self.logger,
            access_token=self.message.accessToken,
        )

        # Emit a NetCDF composite for downstream Net2COG.
        co_suffix = assets["co_pol"]["suffix"]
        base_name = (
            co_path.name[: -len(co_suffix)] if co_path.name.endswith(co_suffix) else co_path.stem
        )
        output_file = Path(settings["output_dir"]) / f"{base_name}{config['output']['suffix']}"
        create_raster_pair_netcdf(co_path, cross_path, output_file, config)

        url = stage(
            output_file,
            output_file.name,
            config["output"]["format"],
            location=self.message.stagingLocation,
            logger=self.logger,
        )
        result.assets["data"] = Asset(
            href=url,
            title=output_file.name,
            media_type=config["output"]["format"],
            roles=["data"],
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="compositor", description="Run the Harmony Compositor Service"
    )
    harmony_service_lib.setup_cli(parser)
    args = parser.parse_args()
    if harmony_service_lib.is_harmony_cli(args):
        harmony_service_lib.run_cli(parser, args, CompositorAdapter)
    else:
        parser.error("Only --harmony CLIs are supported by the service adapter.")


if __name__ == "__main__":
    main()
