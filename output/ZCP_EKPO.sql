WITH
  "U1" AS (
    SELECT
      "EBELN",
      "MATNR",
      "BUKRS",
      "WERKS",
      "LGORT",
      "MATKL",
      "INFNR",
      "MENGE",
      "MEINS"
    FROM "ZBW_POIT"
  )
SELECT *
FROM "U1"