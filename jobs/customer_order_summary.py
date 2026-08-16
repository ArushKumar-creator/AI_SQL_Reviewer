"""
customer_order_summary.py
---
Daily full-refresh job: aggregate total order amount and order count
per customer for all active orders, and write the result to a Delta mart table.

Assumptions:
  - Active orders are identified by status == "ACTIVE". This is a business-rule
    assumption for this implementation; update the filter value if the source
    system uses a different status label.
  - customer_id is expected to be unique in prod.raw.customers. If duplicates
    exist, the inner join will fan out and inflate total_order_amount — treat
    this as a data-quality issue to investigate, not something to silence with
    dropDuplicates().
  - Output table: marts.customer_order_summary. Full overwrite on each run;
    the entire table is replaced rather than merged or appended.
  - No output partitioning: the output grain is one row per customer_id.
"""

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.functions import col, count, sum as _sum


def summarise_customer_orders(orders_df: DataFrame, customers_df: DataFrame) -> DataFrame:
    """
    Filter active orders, validate against the customer dimension, and
    aggregate total spend and order count per customer.

    Args:
        orders_df:    DataFrame with columns (order_id, customer_id, status, amount).
        customers_df: DataFrame with column (customer_id).

    Returns:
        DataFrame with columns (customer_id, total_order_amount, order_count),
        one row per customer that has at least one active order.
    """
    # Filter early to reduce rows carried into the join and shuffle.
    # "ACTIVE" is the business-rule definition of a chargeable order.
    active_orders = orders_df.filter(col("status") == "ACTIVE")

    # Inner join: orders with a NULL or unmatched customer_id (guest orders)
    # are excluded from the result. Assumption: customer_id is unique in
    # customers_df (see file-level assumptions above).
    joined = active_orders.join(customers_df, "customer_id", "inner")

    return joined.groupBy("customer_id").agg(
        _sum("amount").alias("total_order_amount"),
        count("order_id").alias("order_count"),
    )


def main() -> None:
    """
    Production entry point. Reads from Delta tables, applies the transformation,
    and writes the result. Isolated inside main() so that importing
    summarise_customer_orders() during tests does not trigger any Spark I/O.
    """
    ORDERS_TABLE = "prod.raw.orders"
    CUSTOMERS_TABLE = "prod.raw.customers"
    OUTPUT_TABLE = "marts.customer_order_summary"

    spark = SparkSession.builder.appName("CustomerOrderSummary").getOrCreate()

    # Select only the columns this job requires — avoids reading audit fields.
    orders_raw = spark.read.table(ORDERS_TABLE).select(
        "order_id",
        "customer_id",
        "status",
        "amount",
    )

    # Only customer_id is used; no other customer columns are assumed to exist.
    customers = spark.read.table(CUSTOMERS_TABLE).select("customer_id")

    result = summarise_customer_orders(orders_raw, customers)

    # Full overwrite: the entire output table is replaced on each run.
    # No partitionBy: the customer-level grain does not warrant speculative
    # partitioning without evidence of a query pattern that would benefit from it.
    result.write \
        .format("delta") \
        .mode("overwrite") \
        .saveAsTable(OUTPUT_TABLE)


if __name__ == "__main__":
    main()
