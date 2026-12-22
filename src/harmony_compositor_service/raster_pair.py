"""Configuration-driven raster-pair composition for OPERA RTC-S1 browse products."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from harmony_compositor_service.exceptions import GranuleProcessingError


def normalize_image_array(input_array: np.ndarray, vmin: float, vmax: float) -> np.ndarray:
    """Normalize an array to uint8 exactly as the OPERA RTC-S1 Browse service does."""
    input_array = input_array.astype(float)
    scaled_array = (input_array - vmin) / (vmax - vmin)
    scaled_array[np.isnan(input_array)] = 0
    return np.round(np.clip(scaled_array, 0, 1) * 255).astype(np.uint8)


def create_raster_pair_array(
    co_pol_array: np.ndarray,
    cross_pol_array: np.ndarray,
    config: dict[str, Any],
) -> np.ndarray:
    """Create the configured OPERA-style RGBA browse array.

    The reference OPERA service converts power to amplitude with sqrt(),
    normalizes VV and VH independently, then emits [VV, VH, VV, valid-mask].
    """
    if co_pol_array.shape != cross_pol_array.shape:
        raise GranuleProcessingError(
            "Raster-pair inputs must have identical array shapes; "
            f"got {co_pol_array.shape} and {cross_pol_array.shape}."
        )

    processing = config["processing"]
    co_pol_nodata = ~np.isnan(co_pol_array)
    cross_pol_nodata = ~np.isnan(cross_pol_array)

    co_pol_amplitude = np.sqrt(co_pol_array)
    cross_pol_amplitude = np.sqrt(cross_pol_array)

    co_pol = normalize_image_array(co_pol_amplitude, *processing["co_pol_range"])
    cross_pol = normalize_image_array(cross_pol_amplitude, *processing["cross_pol_range"])
    valid_both = (np.logical_and(co_pol_nodata, cross_pol_nodata) * 255).astype(np.uint8)

    sources = {
        "co_pol": co_pol,
        "cross_pol": cross_pol,
        "valid_both": valid_both,
    }
    source_by_channel = {channel["name"]: channel["source"] for channel in config["channels"]}
    return np.stack(
        [sources[source_by_channel[name]] for name in config["output"]["channel_order"]],
        axis=-1,
    )


def create_raster_pair_netcdf(
    co_pol_path: str | Path,
    cross_pol_path: str | Path,
    output_path: str | Path,
    config: dict[str, Any],
) -> Path:
    """Create a georeferenced RGBA NetCDF intended for downstream Net2COG.

    Pixel values are generated with the same algorithm used by
    ``opera-rtc-s1-browse``.  The output contains one raster data variable
    with dimensions ``(rgba_band, y, x)`` so Net2COG can interpret the
    non-spatial dimension as GeoTIFF bands.
    """
    try:
        import rasterio
        from netCDF4 import Dataset
        from pyproj import CRS as PyCRS
    except ImportError as exc:  # pragma: no cover - runtime dependency
        raise GranuleProcessingError(
            "rasterio, netCDF4, and pyproj are required for raster-pair NetCDF processing."
        ) from exc

    co_pol_path = Path(co_pol_path)
    cross_pol_path = Path(cross_pol_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with rasterio.open(co_pol_path) as co_src, rasterio.open(cross_pol_path) as cross_src:
            if co_src.width != cross_src.width or co_src.height != cross_src.height:
                raise GranuleProcessingError("VV and VH raster dimensions do not match.")
            if co_src.transform != cross_src.transform:
                raise GranuleProcessingError("VV and VH raster geotransforms do not match.")
            if co_src.crs != cross_src.crs:
                raise GranuleProcessingError("VV and VH raster projections do not match.")
            if co_src.crs is None:
                raise GranuleProcessingError("OPERA raster input does not define a CRS.")

            transform = co_src.transform
            if transform.b != 0 or transform.d != 0:
                raise GranuleProcessingError(
                    "Rotated/sheared raster transforms are not supported by the OPERA NetCDF output."
                )

            co_pol = co_src.read(1).astype(float)
            cross_pol = cross_src.read(1).astype(float)

            if co_src.nodata is not None and not np.isnan(co_src.nodata):
                co_pol[co_pol == co_src.nodata] = np.nan
            if cross_src.nodata is not None and not np.isnan(cross_src.nodata):
                cross_pol[cross_pol == cross_src.nodata] = np.nan

            browse = create_raster_pair_array(co_pol, cross_pol, config)
            # Net2COG's dimension handling is simplest when the extra dimension
            # is first and the spatial dimensions are named y/x.
            rgba = np.moveaxis(browse, -1, 0)

            x = transform.c + transform.a * (np.arange(co_src.width, dtype=np.float64) + 0.5)
            y = transform.f + transform.e * (np.arange(co_src.height, dtype=np.float64) + 0.5)

            pycrs = PyCRS.from_wkt(co_src.crs.to_wkt())
            cf_crs = pycrs.to_cf()

            output_cfg = config["output"]
            variable_name = output_cfg["variable"]
            channel_dimension = output_cfg["channel_dimension"]

            with Dataset(output_path, "w", format="NETCDF4") as nc:
                nc.createDimension(channel_dimension, rgba.shape[0])
                nc.createDimension("y", co_src.height)
                nc.createDimension("x", co_src.width)

                x_var = nc.createVariable("x", "f8", ("x",))
                y_var = nc.createVariable("y", "f8", ("y",))
                band_var = nc.createVariable(channel_dimension, "u1", (channel_dimension,))
                spatial_ref = nc.createVariable("spatial_ref", "i4")
                data_var = nc.createVariable(
                    variable_name,
                    "u1",
                    (channel_dimension, "y", "x"),
                    zlib=True,
                    complevel=4,
                )

                x_var[:] = x
                y_var[:] = y
                band_var[:] = np.arange(1, rgba.shape[0] + 1, dtype=np.uint8)
                data_var[:] = rgba

                if pycrs.is_geographic:
                    x_var.standard_name = "longitude"
                    x_var.long_name = "longitude"
                    x_var.units = "degrees_east"
                    y_var.standard_name = "latitude"
                    y_var.long_name = "latitude"
                    y_var.units = "degrees_north"
                else:
                    x_var.standard_name = "projection_x_coordinate"
                    x_var.long_name = "x coordinate of projection"
                    x_var.units = "m"
                    y_var.standard_name = "projection_y_coordinate"
                    y_var.long_name = "y coordinate of projection"
                    y_var.units = "m"

                band_var.long_name = "RGBA channel index"
                band_var.channel_names = ",".join(output_cfg["channel_order"])

                for key, value in cf_crs.items():
                    # netCDF attributes cannot represent every Python object
                    # returned by pyproj; scalar/string/list values are sufficient
                    # for the CF CRS metadata Net2COG consumes.
                    if value is None:
                        continue
                    try:
                        spatial_ref.setncattr(key, value)
                    except (TypeError, ValueError):
                        spatial_ref.setncattr(key, str(value))
                spatial_ref.setncattr("spatial_ref", co_src.crs.to_wkt())
                spatial_ref.setncattr("crs_wkt", co_src.crs.to_wkt())
                spatial_ref.setncattr(
                    "GeoTransform",
                    " ".join(
                        str(value)
                        for value in (
                            transform.c,
                            transform.a,
                            transform.b,
                            transform.f,
                            transform.d,
                            transform.e,
                        )
                    ),
                )

                data_var.long_name = config["metadata"]["name"]
                data_var.grid_mapping = "spatial_ref"
                data_var.coordinates = "x y"
                data_var.channel_order = ",".join(output_cfg["channel_order"])
                data_var.source_polarizations = "VV,VH"
                data_var.valid_min = np.uint8(0)
                data_var.valid_max = np.uint8(255)

                nc.compositor_service = "Harmony Compositor Service"
                nc.compositor_config_name = config["metadata"]["name"]
                nc.compositor_config_schema_version = config["metadata"]["schema_version"]
                nc.source_assets = f"{co_pol_path.name},{cross_pol_path.name}"

    except GranuleProcessingError:
        raise
    except Exception as exc:
        raise GranuleProcessingError(
            f"Failed to create raster-pair NetCDF from '{co_pol_path.name}' and "
            f"'{cross_pol_path.name}': {exc}"
        ) from exc

    return output_path


def create_raster_pair_image(
    co_pol_path: str | Path,
    cross_pol_path: str | Path,
    output_path: str | Path,
    config: dict[str, Any],
) -> Path:
    """Create a georeferenced 4-band GeoTIFF matching OPERA browse semantics."""
    try:
        import rasterio
    except ImportError as exc:  # pragma: no cover - runtime dependency
        raise GranuleProcessingError(
            "rasterio is required for raster-pair Compositor processing."
        ) from exc

    co_pol_path = Path(co_pol_path)
    cross_pol_path = Path(cross_pol_path)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with rasterio.open(co_pol_path) as co_src, rasterio.open(cross_pol_path) as cross_src:
            if co_src.width != cross_src.width or co_src.height != cross_src.height:
                raise GranuleProcessingError("VV and VH raster dimensions do not match.")
            if co_src.transform != cross_src.transform:
                raise GranuleProcessingError("VV and VH raster geotransforms do not match.")
            if co_src.crs != cross_src.crs:
                raise GranuleProcessingError("VV and VH raster projections do not match.")

            co_pol = co_src.read(1).astype(float)
            cross_pol = cross_src.read(1).astype(float)

            # Preserve the reference service's NaN-based validity behavior.
            if co_src.nodata is not None and not np.isnan(co_src.nodata):
                co_pol[co_pol == co_src.nodata] = np.nan
            if cross_src.nodata is not None and not np.isnan(cross_src.nodata):
                cross_pol[cross_pol == cross_src.nodata] = np.nan

            browse = create_raster_pair_array(co_pol, cross_pol, config)

            profile = {
                "driver": "GTiff",
                "width": co_src.width,
                "height": co_src.height,
                "count": browse.shape[-1],
                "dtype": config["output"]["dtype"],
                "crs": co_src.crs,
                "transform": co_src.transform,
                "compress": config["output"].get("compression", "LZW").lower(),
                "tiled": bool(config["output"].get("tiled", True)),
            }

            with rasterio.open(output_path, "w", **profile) as dst:
                for index in range(browse.shape[-1]):
                    dst.write(browse[:, :, index], index + 1)

    except GranuleProcessingError:
        raise
    except Exception as exc:
        raise GranuleProcessingError(
            f"Failed to create raster-pair composite from '{co_pol_path.name}' and "
            f"'{cross_pol_path.name}': {exc}"
        ) from exc

    return output_path
