-- Consumo diario por rubro y comercio.
INSERT OVERWRITE {tarjetas_consumos}.consumo_por_comercio
SELECT
  CAST(fecha_hora AS DATE) AS fecha,
  rubro,
  comercio,
  CAST(SUM(monto) AS DECIMAL(18,2)) AS total_consumo,
  COUNT(*) AS num_consumos
FROM {core}.consumos_tarjeta
GROUP BY CAST(fecha_hora AS DATE), rubro, comercio;
