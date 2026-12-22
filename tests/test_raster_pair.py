from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
import pytest

from harmony_compositor_service.raster_pair import (
    create_raster_pair_array,
    create_raster_pair_image,
    create_raster_pair_netcdf,
    normalize_image_array,
)

ROOT = Path(__file__).parents[1]
CONFIG = json.loads((ROOT / "config" / "opera_rtc_s1_dual_pol_compositor_config.json").read_text())
DATA = Path(__file__).parent / "data" / "opera"


def test_normalize_image_array_matches_opera_reference():
    input_array = np.array([0.0, 1.0, 2.0, np.nan])
    output_array = normalize_image_array(input_array, 0, 2)
    assert np.array_equal(output_array, np.array([0, 128, 255, 0]))


def test_create_raster_pair_array_matches_opera_reference():
    test_vv = np.array([[0, 0.0196, 0.10857025, 0.2704, np.nan]])
    test_vh = np.array([[np.nan, 0.0, 0.0025, 0.023716, 0.067081]])
    output_array = create_raster_pair_array(test_vv, test_vh, CONFIG)
    assert output_array.shape == (1, 5, 4)
    assert np.array_equal(output_array[:, :, 0], np.array([[0, 0, 127, 255, 0]]))
    assert np.array_equal(output_array[:, :, 1], np.array([[0, 0, 0, 127, 255]]))
    assert np.array_equal(output_array[:, :, 2], np.array([[0, 0, 127, 255, 0]]))
    assert np.array_equal(output_array[:, :, 3], np.array([[0, 255, 255, 255, 0]]))


def test_create_raster_pair_image_matches_reference_pixels_and_georef(tmp_path):
    output_path = tmp_path / "test_rgb.tif"
    create_raster_pair_image(DATA / "test_VV.tif", DATA / "test_VH.tif", output_path, CONFIG)

    with rasterio.open(output_path) as actual, rasterio.open(DATA / "test_rgb.tif") as expected:
        assert actual.width == expected.width
        assert actual.height == expected.height
        assert actual.count == expected.count == 4
        assert actual.dtypes == expected.dtypes
        assert actual.crs == expected.crs
        assert actual.transform == expected.transform
        np.testing.assert_array_equal(actual.read(), expected.read())


def test_create_raster_pair_netcdf_preserves_reference_pixels_and_georef(tmp_path):
    Dataset = pytest.importorskip("netCDF4").Dataset

    output_path = tmp_path / "test_rgba.nc"
    create_raster_pair_netcdf(DATA / "test_VV.tif", DATA / "test_VH.tif", output_path, CONFIG)

    with rasterio.open(DATA / "test_rgb.tif") as expected, Dataset(output_path) as nc:
        rgba = nc.variables["rgba"][:]
        assert rgba.shape == (4, expected.height, expected.width)
        assert rgba.dtype == np.dtype("uint8")
        np.testing.assert_array_equal(rgba, expected.read())

        assert nc.variables["rgba"].dimensions == ("rgba_band", "y", "x")
        assert nc.variables["rgba"].grid_mapping == "spatial_ref"
        assert nc.variables["rgba"].channel_order == "red,green,blue,alpha"
        assert nc.variables["rgba_band"].channel_names == "red,green,blue,alpha"
        assert "crs_wkt" in nc.variables["spatial_ref"].ncattrs()
        assert "GeoTransform" in nc.variables["spatial_ref"].ncattrs()

        transform = expected.transform
        expected_x = transform.c + transform.a * (np.arange(expected.width) + 0.5)
        expected_y = transform.f + transform.e * (np.arange(expected.height) + 0.5)
        np.testing.assert_allclose(nc.variables["x"][:], expected_x)
        np.testing.assert_allclose(nc.variables["y"][:], expected_y)
