WITH
  "U1" AS (
    SELECT
      "ORDER_ID",
      "CUST_NAME",
      "CITY",
      "AMOUNT",
      "CURRENCY"
    FROM "ZSAM_SO01"
  )
SELECT *
FROM "U1"