# Compositor configuration

Compositor uses checked-in JSON recipes selected by collection.

## Collection registry

`config/collection_configs.json` is the authoritative runtime mapping. Each
entry contains:

- `concept_id`
- `short_name`
- `config`

Example:

```json
{
  "collections": [
    {
      "concept_id": "C1259974840-ASF",
      "short_name": "OPERA_L2_RTC-S1_V1",
      "config": "opera_rtc_s1_dual_pol_compositor_config.json"
    }
  ]
}
```

The concept ID is preferred during lookup. Short name is used as a fallback.

No UMM-Var RelatedURL is required.

## OPERA RTC-S1 recipe

The OPERA recipe is
`config/opera_rtc_s1_dual_pol_compositor_config.json`.

It declares:

- raster-pair input
- `_VV.tif` as co-polarization
- `_VH.tif` as cross-polarization
- square-root normalization ranges
- RGBA channel mapping
- NetCDF output variable and filename suffix

The Python adapter does not contain OPERA normalization ranges or channel
assignments; those remain configuration-driven.

## Adding another collection

Add its validated recipe under `config/`, then register the collection in
`config/collection_configs.json`. No UMM-Var curation is needed.
