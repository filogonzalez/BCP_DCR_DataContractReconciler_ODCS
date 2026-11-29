-- Abonos, cargos y número de movimientos por cuenta y día de proceso.
INSERT OVERWRITE {cuentas_saldos}.movimiento_diario
SELECT
  fecha_proceso AS fecha,
  cuenta_id,
  CAST(SUM(CASE WHEN tipo = 'abono' THEN monto ELSE 0 END) AS DECIMAL(18,2)) AS total_abonos,
  CAST(SUM(CASE WHEN tipo = 'cargo' THEN monto ELSE 0 END) AS DECIMAL(18,2)) AS total_cargos,
  COUNT(*) AS num_movimientos
FROM {core}.movimiento_core
GROUP BY fecha_proceso, cuenta_id;
