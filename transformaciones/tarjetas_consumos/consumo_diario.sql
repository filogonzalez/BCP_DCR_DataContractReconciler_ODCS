-- Consumo diario por tarjeta y titular. El nombre del titular viene de core.consumos_tarjeta.
INSERT OVERWRITE {tarjetas_consumos}.consumo_diario
SELECT
  CAST(fecha_hora AS DATE) AS fecha,
  tarjeta_id,
  cliente_id,
  MAX(nombre_titular) AS nombre_titular,
  CAST(SUM(monto) AS DECIMAL(18,2)) AS total_consumo,
  COUNT(*) AS num_consumos
FROM {core}.consumos_tarjeta
GROUP BY CAST(fecha_hora AS DATE), tarjeta_id, cliente_id;
