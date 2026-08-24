"""
auto_fix_sample.py
---
Milestone 2 fixture: demonstrates the review-loop auto-fix pipeline
(REVIEW → AUTO-FIX → REAL TEST → RE-REVIEW).

Original planted defect (now auto-fixed by review-loop):
  In select_guest_orders() — col("customer_id") == None
  Corrected to: col("customer_id").isNull()
  Skill check: pyspark-review, Check 3 — NULL Handling

The transformation is isolated in select_guest_orders() so that importing it
during tests does not create a SparkSession or trigger any Spark I/O.
"""

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import col


def select_guest_orders(orders_df: DataFrame) -> DataFrame:
    """
    Return only guest orders — rows where customer_id is NULL.

    Args:
        orders_df: DataFrame with columns (order_id, customer_id).

    Returns:
        DataFrame containing only the rows whose customer_id is NULL.
    """
    # Uses .isNull() rather than Python equality (== None), which does not
    # follow PySpark NULL semantics. Auto-fixed by review-loop.
    return orders_df.filter(col("customer_id").isNull())


def main() -> None:
    spark = SparkSession.builder.appName("AutoFixSample").getOrCreate()

    orders = spark.createDataFrame(
        [("O1", "C1"), ("O2", None), ("O3", "C3")],
        schema=["order_id", "customer_id"],
    )

    select_guest_orders(orders).show()


if __name__ == "__main__":
    main()
