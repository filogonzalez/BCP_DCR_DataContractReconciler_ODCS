-- Saldo de cierre por cuenta y fecha para los últimos 60 días: saldo inicial más movimientos acumulados hasta cada fecha.
INSERT OVERWRITE {cuentas_saldos}.saldo_diario
WITH fechas AS (
  SELECT date_sub(current_date(), 60 - CAST(id AS INT)) AS fecha
  FROM range(60)
),
movimiento_neto AS (
  SELECT cuenta_id, fecha_proceso AS fecha,
         SUM(CASE WHEN tipo = 'abono' THEN monto ELSE -monto END) AS neto
  FROM {core}.movimiento_core
  GROUP BY cuenta_id, fecha_proceso
),
cuenta_fecha AS (
  SELECT f.fecha, c.cuenta_id, c.agencia_id, c.moneda, c.saldo_inicial
  FROM fechas f
  CROSS JOIN {core}.cuentas c
),
acumulado AS (
  SELECT cf.fecha, cf.cuenta_id, cf.agencia_id, cf.moneda,
         cf.saldo_inicial + COALESCE(SUM(m.neto), 0) AS saldo
  FROM cuenta_fecha cf
  LEFT JOIN movimiento_neto m ON m.cuenta_id = cf.cuenta_id AND m.fecha <= cf.fecha
  GROUP BY cf.fecha, cf.cuenta_id, cf.agencia_id, cf.moneda, cf.saldo_inicial
)
SELECT fecha, cuenta_id, agencia_id, moneda, CAST(saldo AS DECIMAL(18,2)) AS saldo_cierre
FROM acumulado;
