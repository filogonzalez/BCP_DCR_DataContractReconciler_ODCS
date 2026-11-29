-- Duplicado funcional de saldo_diario, usado solo por el escenario de duplicados.
INSERT OVERWRITE {cuentas_saldos}.saldos_cierre_cuenta
SELECT fecha, cuenta_id, agencia_id, moneda, saldo_cierre
FROM {cuentas_saldos}.saldo_diario;
