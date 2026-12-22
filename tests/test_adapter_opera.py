from pystac import Asset, Item

from harmony_compositor_service.adapter import (
    _asset_href_with_suffix,
    _source_collection_id,
    _source_short_name,
)


def _item(*hrefs: str) -> Item:
    item = Item(
        id="OPERA_TEST",
        geometry=None,
        bbox=None,
        datetime=None,
        properties={
            "start_datetime": "2026-01-01T00:00:00Z",
            "end_datetime": "2026-01-01T00:01:00Z",
        },
    )
    for index, href in enumerate(hrefs):
        item.add_asset(str(index), Asset(href=href, roles=["data"]))
    return item


def test_asset_href_with_suffix_uses_explicit_asset_ignoring_query_string():
    href = "https://example.test/granule_VV.tif?A-api-request-uuid=abc"
    assert _asset_href_with_suffix(_item(href), "_VV.tif") == href


def test_asset_href_with_suffix_derives_opera_sibling_from_h5_and_preserves_query():
    h5 = "https://example.test/path/OPERA_L2_RTC-S1_TEST_v1.0.h5?A-api-request-uuid=abc"
    assert _asset_href_with_suffix(_item(h5), "_VV.tif") == (
        "https://example.test/path/OPERA_L2_RTC-S1_TEST_v1.0_VV.tif?A-api-request-uuid=abc"
    )
    assert _asset_href_with_suffix(_item(h5), "_VH.tif") == (
        "https://example.test/path/OPERA_L2_RTC-S1_TEST_v1.0_VH.tif?A-api-request-uuid=abc"
    )


def test_source_short_name_supports_model_and_dict():
    class Source:
        collection = "C1259974840-ASF"
        shortName = "OPERA_L2_RTC-S1_V1"

    assert _source_collection_id(Source()) == "C1259974840-ASF"
    assert _source_collection_id({"collection": "C1259974840-ASF"}) == "C1259974840-ASF"
    assert _source_short_name(Source()) == "OPERA_L2_RTC-S1_V1"
    assert _source_short_name({"shortName": "OPERA_L2_RTC-S1_V1"}) == "OPERA_L2_RTC-S1_V1"
