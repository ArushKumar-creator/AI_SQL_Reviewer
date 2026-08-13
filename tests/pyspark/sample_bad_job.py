"""
customer_order_analytics.py
---
Daily Databricks job: enrich raw orders with customer and product data,
compute per-customer spend summaries, and write results to Delta mart tables.
"""

from pyspark.sql import SparkSession
from pyspark.sql.functions import col, sum as _sum, count, udf
from pyspark.sql.types import StringType

spark = SparkSession.builder.appName("CustomerOrderAnalytics").getOrCreate()

# -- 1. Load raw orders --------------------------------------------------------

# SELECT * reads all columns, including internal audit fields not used below.
orders_raw = spark.sql("SELECT * FROM prod.raw.orders")

# Hardcoded start date -- must be updated manually for each reporting period.
orders = orders_raw.filter(col("order_date") >= "2024-01-01")

# -- 2. Standardise order status -----------------------------------------------

# Uses RDD map to strip and uppercase the status field.
# The same result could be achieved with withColumn() + trim() + upper().
orders_rdd = orders.rdd.map(
    lambda r: (
        r["order_id"],
        r["customer_id"],
        r["order_date"],
        r["status"].strip().upper() if r["status"] else "UNKNOWN",
        r["amount"],
    )
)
orders = orders_rdd.toDF(["order_id", "customer_id", "order_date", "status", "amount"])

# -- 3. Filter out guest orders (no customer assigned) -------------------------

# Intends to keep only orders that have a customer_id.
# Uses Python == None rather than the PySpark .isNotNull() API.
orders_with_customer = orders.filter(col("customer_id") == None)

# -- 4. Enrich orders with line-item detail ------------------------------------

# order_items contains one row per line item -- an order with three items
# produces three rows in order_items. Joining without aggregating order_items
# first may multiply each order row by the number of its line items.
order_items = spark.read.table("prod.raw.order_items")
enriched = orders_with_customer.join(order_items, "order_id", "left")

# -- 5. Row count sanity check -------------------------------------------------

# cache() is called here, but enriched is only used for this single count.
# It is not referenced again, so the cache provides no reuse benefit.
enriched.cache()
print(f"Enriched row count: {enriched.count()}")

# -- 6. Load promo code reference data ----------------------------------------

# Collects the entire promo_codes table to the driver with no filter or limit.
# If the table is large, this will attempt to load all rows into driver memory.
promo_codes = spark.read.table("prod.raw.promo_codes")
all_promos = promo_codes.collect()
print(f"Active promo codes loaded: {len(all_promos)}")

# -- 7. Join to customer dimension and normalise country -----------------------

customers = spark.read.table("prod.raw.customers")

# A Python UDF normalises the country name by stripping whitespace and
# uppercasing. pyspark.sql.functions.upper() and trim() would avoid
# Python serialisation overhead and allow Catalyst to optimise the expression.
@udf(StringType())
def normalise_country(country):
    if country is None:
        return None
    return country.strip().upper()

joined = orders_with_customer.join(customers, "customer_id", "inner")
joined = joined.withColumn("country_clean", normalise_country(col("country")))

# -- 8. Aggregate customer spend -----------------------------------------------

# joined is counted twice in succession with no cache in between.
# Each count() triggers a full recomputation of joined from the source tables.
print(f"Row count before aggregation: {joined.count()}")
print(f"Confirming row count:         {joined.count()}")

customer_spend = joined.groupBy("customer_id", "country_clean").agg(
    _sum("amount").alias("total_spend"),
    count("order_id").alias("order_count"),
)

# -- 9. Summary stats ----------------------------------------------------------

# toPandas() pulls the full customer_spend DataFrame to the driver.
# The row count depends on the number of distinct customers in the filtered set.
spend_pd = customer_spend.toPandas()
print(spend_pd.describe())

# -- 10. Write results ---------------------------------------------------------

# repartition(1) routes all data through a single executor before writing.
# This produces one output file but is a potential bottleneck if
# customer_spend contains a large number of rows.
customer_spend.repartition(1).write \
    .format("delta") \
    .mode("overwrite") \
    .saveAsTable("marts.customer_spend_export")

# Overwrites a partitioned Delta table without confirming whether
# spark.sql.sources.partitionOverwriteMode is set to "dynamic".
# Depending on that configuration, this run may replace all existing
# partitions rather than only those present in this batch.
customer_spend.write \
    .format("delta") \
    .mode("overwrite") \
    .partitionBy("country_clean") \
    .saveAsTable("marts.customer_spend_by_country")
