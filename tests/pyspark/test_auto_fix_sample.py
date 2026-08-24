"""
test_auto_fix_sample.py
---
Verifies select_guest_orders() from jobs/auto_fix_sample.py returns only
rows whose customer_id is NULL.

This test fails while the intentional == None defect is present and passes
once the correct .isNull() API is used, so it provides real validation for
the review-loop auto-fix experiment.
"""

from pyspark.sql.types import StringType, StructField, StructType

from jobs.auto_fix_sample import select_guest_orders


ORDERS_SCHEMA = StructType([
    StructField("order_id",    StringType(), nullable=False),
    StructField("customer_id", StringType(), nullable=True),
])


def test_only_null_customer_id_rows_are_returned(spark):
    orders_df = spark.createDataFrame(
        [
            ("O1", "C1"),
            ("O2", None),
            ("O3", "C3"),
            ("O4", None),
        ],
        schema=ORDERS_SCHEMA,
    )

    result = select_guest_orders(orders_df).collect()

    assert len(result) == 2
    assert {row["order_id"] for row in result} == {"O2", "O4"}
    assert all(row["customer_id"] is None for row in result)
