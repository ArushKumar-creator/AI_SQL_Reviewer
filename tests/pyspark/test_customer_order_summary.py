"""
test_customer_order_summary.py
---
Unit tests for summarise_customer_orders() from jobs/customer_order_summary.py.
Tests use small in-memory DataFrames — no external tables or cluster required.

The if __name__ == "__main__" guard in the job ensures that importing
summarise_customer_orders here does not create a SparkSession, read any
production tables, or write to Delta.
"""

import pytest
from pyspark.sql.types import DoubleType, StringType, StructField, StructType

from jobs.customer_order_summary import summarise_customer_orders


ORDERS_SCHEMA = StructType([
    StructField("order_id",    StringType(), nullable=False),
    StructField("customer_id", StringType(), nullable=True),
    StructField("status",      StringType(), nullable=True),
    StructField("amount",      DoubleType(), nullable=True),
])

CUSTOMERS_SCHEMA = StructType([
    StructField("customer_id", StringType(), nullable=False),
])


def make_dataframes(spark, orders_data, customers_data):
    """Create typed in-memory DataFrames from plain Python lists."""
    return (
        spark.createDataFrame(orders_data, schema=ORDERS_SCHEMA),
        spark.createDataFrame(customers_data, schema=CUSTOMERS_SCHEMA),
    )


# -- Tests ----------------------------------------------------------------------

def test_single_order_produces_correct_totals(spark):
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[("O1", "C1", "ACTIVE", 100.00)],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["customer_id"] == "C1"
    assert result[0]["total_order_amount"] == pytest.approx(100.00)
    assert result[0]["order_count"] == 1


def test_multiple_orders_per_customer_are_summed(spark):
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1", "ACTIVE", 50.00),
            ("O2", "C1", "ACTIVE", 75.00),
            ("O3", "C1", "ACTIVE", 25.00),
        ],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["total_order_amount"] == pytest.approx(150.00)
    assert result[0]["order_count"] == 3


def test_inactive_orders_are_excluded(spark):
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1", "ACTIVE",   100.00),
            ("O2", "C1", "INACTIVE", 200.00),
        ],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["total_order_amount"] == pytest.approx(100.00)
    assert result[0]["order_count"] == 1


def test_all_orders_inactive_produces_empty_output(spark):
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1", "INACTIVE",  100.00),
            ("O2", "C2", "CANCELLED",  50.00),
        ],
        customers_data=[("C1",), ("C2",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert result == []


def test_guest_orders_excluded_by_inner_join(spark):
    # NULL customer_id: no match in customers; dropped by the inner join.
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1",  "ACTIVE", 100.00),
            ("O2", None,  "ACTIVE",  50.00),
        ],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["customer_id"] == "C1"
    assert result[0]["order_count"] == 1


def test_unmatched_customer_id_excluded_by_inner_join(spark):
    # Non-NULL customer_id with no corresponding record in customers:
    # also excluded by the inner join, not by a NULL check.
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1",        "ACTIVE", 100.00),
            ("O2", "C_UNKNOWN", "ACTIVE",  50.00),
        ],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["customer_id"] == "C1"
    assert result[0]["order_count"] == 1


def test_zero_amount_order_is_included(spark):
    # A zero-amount order is a valid active order and must appear in the output.
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[("O1", "C1", "ACTIVE", 0.00)],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["total_order_amount"] == pytest.approx(0.00)
    assert result[0]["order_count"] == 1


def test_multiple_customers_are_aggregated_independently(spark):
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1", "ACTIVE", 100.00),
            ("O2", "C1", "ACTIVE",  50.00),
            ("O3", "C2", "ACTIVE", 200.00),
            ("O4", "C2", "ACTIVE", 100.00),
        ],
        customers_data=[("C1",), ("C2",)],
    )
    rows = {
        row["customer_id"]: row
        for row in summarise_customer_orders(orders_df, customers_df).collect()
    }

    assert len(rows) == 2
    assert rows["C1"]["total_order_amount"] == pytest.approx(150.00)
    assert rows["C1"]["order_count"] == 2
    assert rows["C2"]["total_order_amount"] == pytest.approx(300.00)
    assert rows["C2"]["order_count"] == 2


def test_empty_orders_produces_empty_output(spark):
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert result == []


def test_null_amount_is_excluded_from_sum_but_order_is_counted(spark):
    # PySpark SUM follows SQL semantics: NULLs are ignored, not treated as 0.
    # A NULL amount contributes nothing to total_order_amount, but the order
    # row is still counted because count("order_id") counts non-NULL order_ids.
    orders_df, customers_df = make_dataframes(
        spark,
        orders_data=[
            ("O1", "C1", "ACTIVE", 100.00),
            ("O2", "C1", "ACTIVE",   None),
        ],
        customers_data=[("C1",)],
    )
    result = summarise_customer_orders(orders_df, customers_df).collect()

    assert len(result) == 1
    assert result[0]["total_order_amount"] == pytest.approx(100.00)
    assert result[0]["order_count"] == 2
