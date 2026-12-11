WITH
  "ROOT_ZCP_ZAIS_EKPO" AS (
    SELECT
    "EBELN",
    "EBELP",
    "AEDAT",
    "EMATN",
    "WERKS",
    "KTMNG",
    "MENGE",
    "MEINS",
    "BPRME",
    "BSTYP",
    "BSART",
    "SPRAS",
    "ZTERM"
    FROM "ZAIS_EKPO"
  )
SELECT *
FROM "ROOT_ZCP_ZAIS_EKPO"