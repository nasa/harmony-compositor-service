# Compositor architecture

The Compositor is configuration-driven. Product recipes are packaged with the
service and selected by Harmony collection identity.

## Runtime configuration resolution

`config/collection_configs.json` maps a collection concept ID and short name to
a checked-in JSON recipe. The concept ID is preferred; the short name is a
fallback for local/test messages.

There is no runtime dependency on UMM-Var RelatedURL configuration.

## OPERA RTC-S1

For `C1259974840-ASF` (`OPERA_L2_RTC-S1_V1`), the registered recipe selects the
`_VV.tif` and `_VH.tif` assets, performs the configured dual-polarization
composition, and emits a georeferenced RGBA NetCDF for downstream Net2COG and
HyBIG processing.

The adapter contains generic routing/download/staging behavior. OPERA-specific
asset suffixes, ranges, channel mapping, and output naming remain in JSON
configuration.
