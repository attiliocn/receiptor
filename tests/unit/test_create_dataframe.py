from __future__ import annotations

import numpy as np

from receiptor import create_dataframe


def test_create_dataframe_empty_items() -> None:
    df = create_dataframe([])

    assert df.empty


def test_create_dataframe_expected_columns_and_types() -> None:
    items = [
        {
            "item_name": "ARROZ",
            "quantity": "1,000",
            "unit": "KG",
            "unit_price": "7,99",
        }
    ]

    df = create_dataframe(items)

    assert list(df.columns) == [
        "item_name",
        "quantity",
        "unit",
        "unit_price",
        "quantity_float",
        "unit_price_float",
        "total_price_float",
        "issue_date",
        "issue_month",
        "store_name",
        "cnpj",
        "city",
        "state",
    ]
    assert df.loc[0, "quantity_float"] == 1.0
    assert df.loc[0, "unit_price_float"] == 7.99
    assert df.loc[0, "total_price_float"] == 7.99
    assert df.loc[0, "store_name"] == ""


def test_create_dataframe_with_metadata_and_rounding() -> None:
    items = [
        {
            "item_name": "PAO FRANCES kg",
            "quantity": "0,552",
            "unit": "KG",
            "unit_price": "15,99",
        }
    ]
    metadata = {
        "issue_date": "2026-11-03",
        "issue_month": "2026-11",
        "store_name": "REDE KRILL SUPERMERCADOS LTDA",
        "cnpj": "21.010.503/0022-42",
        "city": "SAO SEBASTIAO",
        "state": "SP",
    }

    df = create_dataframe(items, metadata=metadata)

    # 0.552 * 15.99 = 8.82648 -> 8.83 (ROUND_HALF_UP)
    assert df.loc[0, "total_price_float"] == 8.83
    assert df.loc[0, "issue_date"] == "2026-11-03"
    assert df.loc[0, "issue_month"] == "2026-11"
    assert df.loc[0, "store_name"] == "REDE KRILL SUPERMERCADOS LTDA"
    assert df.loc[0, "cnpj"] == "21.010.503/0022-42"
    assert df.loc[0, "city"] == "SAO SEBASTIAO"
    assert df.loc[0, "state"] == "SP"


def test_create_dataframe_partial_conversion_failure() -> None:
    items = [
        {
            "item_name": "INVALID PRICE",
            "quantity": "1,000",
            "unit": "UN",
            "unit_price": "oops",
        }
    ]

    df = create_dataframe(items)

    assert df.loc[0, "quantity_float"] == 1.0
    assert np.isnan(df.loc[0, "unit_price_float"])
    assert np.isnan(df.loc[0, "total_price_float"])
