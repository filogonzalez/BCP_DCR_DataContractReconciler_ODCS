-- Semilla del mock de Collibra. Incluye un atributo no aprobado y una clasificación distinta al contrato para registrar un conflicto.
INSERT OVERWRITE {catalogo_gob}.{esquema_collibra}.activos_negocio
SELECT * FROM VALUES
  ('cuentas_saldos', 'saldo_diario', CAST(NULL AS STRING), 'banca_personas', 'equipo.cuentas', 'steward.banca_personas', array('saldo de cierre', 'cuenta de ahorros'), 'confidencial', 'certificado', 'Saldo al cierre del día por cuenta de ahorros y corrientes. Base para la analítica interna y los reportes de gestión.', true, CAST(current_date() AS TIMESTAMP)),
  ('cuentas_saldos', 'saldo_diario', 'saldo_cierre', 'banca_personas', 'equipo.cuentas', 'steward.banca_personas', array('saldo de cierre'), 'interno', 'certificado', 'Saldo de cierre del día en la moneda de la cuenta.', true, CAST(current_date() AS TIMESTAMP)),
  ('cuentas_saldos', 'saldo_diario', 'cuenta_id', 'banca_personas', 'equipo.cuentas', 'steward.banca_personas', array('identificador de cuenta'), 'confidencial', 'certificado', 'Identificador interno de la cuenta.', true, CAST(current_date() AS TIMESTAMP)),
  ('cuentas_saldos', 'movimiento_diario', CAST(NULL AS STRING), 'banca_personas', 'equipo.cuentas', 'steward.banca_personas', array('movimiento'), 'confidencial', 'pendiente', 'Abonos, cargos y número de movimientos por cuenta y día.', true, CAST(current_date() AS TIMESTAMP)),
  ('cuentas_saldos', 'saldo_prom_mensual', CAST(NULL AS STRING), 'banca_personas', 'equipo.cuentas', 'steward.banca_personas', array('saldo promedio mensual'), 'confidencial', 'pendiente', 'Saldo promedio del mes por cuenta, calculado sobre los saldos de cierre diarios.', true, CAST(current_date() AS TIMESTAMP)),
  ('tarjetas_consumos', 'consumo_diario', CAST(NULL AS STRING), 'banca_personas', 'equipo.tarjetas', 'steward.banca_personas', array('consumo con tarjeta'), 'restringido', 'certificado', 'Consumo diario por tarjeta y titular. El nombre del titular se enmascara en las consultas.', true, CAST(current_date() AS TIMESTAMP)),
  ('tarjetas_consumos', 'consumo_diario', 'nombre_titular', 'banca_personas', 'equipo.tarjetas', 'steward.banca_personas', array('titular de tarjeta'), 'restringido', 'certificado', 'Nombre del titular de la tarjeta. Dato personal, enmascarado.', true, CAST(current_date() AS TIMESTAMP)),
  ('tarjetas_consumos', 'consumo_por_comercio', CAST(NULL AS STRING), 'banca_personas', 'equipo.tarjetas', 'steward.banca_personas', array('rubro de comercio'), 'interno', 'pendiente', 'Consumo diario por rubro y comercio.', false, CAST(current_date() AS TIMESTAMP))
AS activos(producto, tabla, columna, dominio, responsable, steward, terminos, clasificacion, certificacion, descripcion_negocio, aprobado, actualizado_en);

INSERT OVERWRITE {catalogo_gob}.{esquema_collibra}.glosario
SELECT * FROM VALUES
  ('Saldo de cierre', 'Saldo de una cuenta al cierre de un día, expresado en la moneda de la cuenta.', 'banca_personas'),
  ('Saldo promedio mensual', 'Promedio de los saldos de cierre diarios de una cuenta durante un mes calendario.', 'banca_personas'),
  ('Movimiento', 'Abono o cargo registrado en una cuenta en una fecha de proceso.', 'banca_personas'),
  ('Cuenta de ahorros', 'Cuenta que permite depósitos y retiros y genera intereses, sin plazo fijo.', 'banca_personas'),
  ('Cuenta corriente', 'Cuenta a la vista que permite registrar operaciones diarias y emitir cheques.', 'banca_personas'),
  ('Rubro de comercio', 'Clasificación del giro del comercio donde se realiza un consumo con tarjeta.', 'banca_personas')
AS glosario(termino, definicion, dominio);
