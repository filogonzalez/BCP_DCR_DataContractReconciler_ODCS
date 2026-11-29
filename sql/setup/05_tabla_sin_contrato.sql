-- Tabla de conciliación sin contrato. Sirve para mostrar la brecha de cobertura del demo.
CREATE TABLE IF NOT EXISTS {cuentas_saldos}.tmp_conciliacion (
  fecha DATE COMMENT 'Fecha de la conciliación.',
  agencia_id STRING COMMENT 'Agencia conciliada.',
  diferencia DECIMAL(18,2) COMMENT 'Diferencia entre saldos contables y saldos del core.',
  estado STRING COMMENT 'Estado de la conciliación: pendiente o conciliado.'
)
USING DELTA
COMMENT 'Tabla temporal de conciliación de saldos. No tiene contrato de datos. Datos ficticios.';

INSERT OVERWRITE {cuentas_saldos}.tmp_conciliacion
SELECT
  date_sub(current_date(), 1) AS fecha,
  concat('AG', lpad(CAST(id + 1 AS STRING), 2, '0')) AS agencia_id,
  CAST(pmod(hash(id, 'diferencia'), 5000) - 2500 AS DECIMAL(18,2)) AS diferencia,
  CASE WHEN pmod(hash(id, 'estado'), 4) = 0 THEN 'pendiente' ELSE 'conciliado' END AS estado
FROM range(12);
