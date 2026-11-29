-- Consumidor de riesgo: exposición diaria por agencia a partir de saldo_diario. No está gestionada por contrato.
CREATE TABLE IF NOT EXISTS {riesgo}.exposicion_diaria (
  fecha DATE COMMENT 'Fecha del saldo.',
  agencia_id STRING COMMENT 'Agencia de la cuenta.',
  saldo_total DECIMAL(20,2) COMMENT 'Suma de los saldos de cierre de las cuentas de la agencia en la fecha.',
  num_cuentas BIGINT COMMENT 'Número de cuentas consideradas en la agencia y fecha.'
)
USING DELTA
COMMENT 'Exposición diaria por agencia para riesgo. Se construye desde cuentas_saldos.saldo_diario. Datos ficticios.';

INSERT OVERWRITE {riesgo}.exposicion_diaria
SELECT
  sd.fecha,
  cu.agencia_id,
  CAST(SUM(sd.saldo_cierre) AS DECIMAL(20,2)) AS saldo_total,
  COUNT(*) AS num_cuentas
FROM {cuentas_saldos}.saldo_diario sd
JOIN {core}.cuentas cu ON cu.cuenta_id = sd.cuenta_id
GROUP BY sd.fecha, cu.agencia_id;
