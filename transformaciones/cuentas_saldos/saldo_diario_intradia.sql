-- Actualiza los últimos 3 días de saldo_diario con los movimientos intradía; la historia anterior se conserva.
MERGE INTO {cuentas_saldos}.saldo_diario AS destino
USING (
  WITH base AS (
    SELECT cuenta_id, agencia_id, moneda, saldo_cierre
    FROM {cuentas_saldos}.saldo_diario
    WHERE fecha = date_sub(current_date(), 3)
  ),
  fechas AS (
    SELECT date_sub(current_date(), 2 - CAST(id AS INT)) AS fecha
    FROM range(3)
  ),
  neto AS (
    SELECT cuenta_id, fecha_proceso AS fecha,
           SUM(CASE WHEN tipo = 'abono' THEN monto ELSE -monto END) AS neto
    FROM {core}.movimiento_intradia
    WHERE fecha_proceso >= date_sub(current_date(), 2)
    GROUP BY cuenta_id, fecha_proceso
  )
  SELECT f.fecha, b.cuenta_id, b.agencia_id, b.moneda,
         CAST(b.saldo_cierre + COALESCE(SUM(n.neto), 0) AS DECIMAL(18,2)) AS saldo_cierre
  FROM fechas f
  CROSS JOIN base b
  LEFT JOIN neto n ON n.cuenta_id = b.cuenta_id AND n.fecha <= f.fecha
  GROUP BY f.fecha, b.cuenta_id, b.agencia_id, b.moneda, b.saldo_cierre
) AS origen
ON destino.fecha = origen.fecha AND destino.cuenta_id = origen.cuenta_id
WHEN MATCHED THEN UPDATE SET destino.saldo_cierre = origen.saldo_cierre
WHEN NOT MATCHED THEN INSERT (fecha, cuenta_id, agencia_id, moneda, saldo_cierre)
  VALUES (origen.fecha, origen.cuenta_id, origen.agencia_id, origen.moneda, origen.saldo_cierre);
