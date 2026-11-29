-- Saldo promedio del mes por cuenta, calculado sobre los saldos de cierre diarios.
INSERT OVERWRITE {cuentas_saldos}.saldo_prom_mensual
SELECT
  trunc(fecha, 'MM') AS mes,
  cuenta_id,
  CAST(AVG(saldo_cierre) AS DECIMAL(18,2)) AS saldo_promedio
FROM {cuentas_saldos}.saldo_diario
GROUP BY trunc(fecha, 'MM'), cuenta_id;
