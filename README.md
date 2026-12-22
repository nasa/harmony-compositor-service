# Harmony Compositor Service

Configuration-driven Harmony service for producing multi-channel browse
intermediates.

## Configuration model

Runtime configuration is selected by collection. The authoritative mapping is:

`config/collection_configs.json`

The service prefers the Harmony collection concept ID and can fall back to the
collection short name. Recipes are checked into the image and validated against
`config/config_schema.json`.

**UMM-Var RelatedURL configuration is not used.**

## Current OPERA RTC-S1 support

Registered collection:

- Concept ID: `C1259974840-ASF`
- Short name: `OPERA_L2_RTC-S1_V1`
- Recipe: `config/opera_rtc_s1_dual_pol_compositor_config.json`

The OPERA path:

1. selects `_VV.tif` and `_VH.tif` from the Query CMR STAC item;
2. converts power to amplitude with square root;
3. normalizes VV using `0.14..0.52`;
4. normalizes VH using `0.05..0.259`;
5. creates RGBA as `[VV, VH, VV, valid(VV and VH)]`;
6. writes a georeferenced `uint8` NetCDF with `rgba(rgba_band, y, x)`;
7. stages the NetCDF for downstream Net2COG / HyBIG.

The science values above are supplied by JSON configuration, not hard-coded in
the adapter.

## Repository layout

```text
config/
  collection_configs.json
  config_schema.json
  opera_rtc_s1_dual_pol_compositor_config.json
  misr_dhr_natural_color_compositor_config.json
src/harmony_compositor_service/
  adapter.py
  config_utility.py
  core.py
  raster_pair.py
tests/
```

## Development

```bash
uv sync --extra dev
uv run pytest -m "not integration"
uv run ruff check src tests
```

## Adding another collection

After a product recipe is validated:

1. add its JSON recipe under `config/`;
2. add the collection concept ID, short name, and recipe filename to
   `config/collection_configs.json`;
3. add unit/integration tests.

MISR remains available as a recipe in the repository but is not registered in
the collection registry yet. It can be addressed after OPERA validation is
complete.
