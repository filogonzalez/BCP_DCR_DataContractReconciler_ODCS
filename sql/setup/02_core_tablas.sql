-- Tablas fuente del esquema core (datos ficticios de BCP Perú).
CREATE TABLE IF NOT EXISTS {core}.agencias (
  agencia_id STRING COMMENT 'Identificador de la agencia, por ejemplo AG01.',
  nombre STRING COMMENT 'Nombre de la agencia.',
  region STRING COMMENT 'Región geográfica de la agencia.'
)
USING DELTA
COMMENT 'Agencias de BCP en Perú. Carga mensual de referencia. Datos ficticios.';

CREATE TABLE IF NOT EXISTS {core}.clientes (
  cliente_id STRING COMMENT 'Identificador interno del cliente.',
  nombre_completo STRING COMMENT 'Nombre completo del cliente. Dato personal.',
  documento_identidad STRING COMMENT 'Documento de identidad del cliente. Dato personal.',
  email STRING COMMENT 'Correo electrónico del cliente. Dato personal.',
  telefono STRING COMMENT 'Teléfono celular del cliente. Dato personal.',
  segmento STRING COMMENT 'Segmento comercial: Masivo, Preferente, Premium o Pyme.',
  fecha_alta DATE COMMENT 'Fecha de alta del cliente en el banco.'
)
USING DELTA
COMMENT 'Clientes de BCP. Datos ficticios con campos personales.';

CREATE TABLE IF NOT EXISTS {core}.cuentas (
  cuenta_id STRING COMMENT 'Identificador interno de la cuenta.',
  cliente_id STRING COMMENT 'Titular de la cuenta, referencia a clientes.',
  tipo_cuenta STRING COMMENT 'Tipo de cuenta: ahorros o corriente.',
  moneda STRING COMMENT 'Moneda de la cuenta: PEN o USD.',
  agencia_id STRING COMMENT 'Agencia donde se abrió la cuenta.',
  fecha_apertura DATE COMMENT 'Fecha de apertura de la cuenta.',
  saldo_inicial DECIMAL(18,2) COMMENT 'Saldo al abrir la cuenta, en la moneda de la cuenta.',
  estado STRING COMMENT 'Estado de la cuenta: activa, inactiva o bloqueada.'
)
USING DELTA
COMMENT 'Cuentas de ahorros y corrientes de BCP. Datos ficticios.';

CREATE TABLE IF NOT EXISTS {core}.movimiento_core (
  movimiento_id STRING COMMENT 'Identificador del movimiento.',
  cuenta_id STRING COMMENT 'Cuenta afectada por el movimiento.',
  fecha_hora TIMESTAMP COMMENT 'Fecha y hora en que ocurrió el movimiento.',
  fecha_proceso DATE COMMENT 'Fecha de proceso contable del movimiento.',
  monto DECIMAL(18,2) COMMENT 'Monto del movimiento, siempre positivo. El tipo indica el sentido.',
  tipo STRING COMMENT 'Tipo de movimiento: abono o cargo.',
  canal STRING COMMENT 'Canal por el que se registró el movimiento.'
)
USING DELTA
COMMENT 'Movimientos del núcleo. Carga diaria en lote a las 05:00 con la fecha de proceso del día anterior. Datos ficticios.';

CREATE TABLE IF NOT EXISTS {core}.movimiento_intradia (
  movimiento_id STRING COMMENT 'Identificador del movimiento.',
  cuenta_id STRING COMMENT 'Cuenta afectada por el movimiento.',
  fecha_hora TIMESTAMP COMMENT 'Fecha y hora en que ocurrió el movimiento.',
  fecha_proceso DATE COMMENT 'Fecha de proceso contable del movimiento.',
  monto DECIMAL(18,2) COMMENT 'Monto del movimiento, siempre positivo. El tipo indica el sentido.',
  tipo STRING COMMENT 'Tipo de movimiento: abono o cargo.',
  canal STRING COMMENT 'Canal por el que se registró el movimiento.'
)
USING DELTA
COMMENT 'Movimientos intradía con carga horaria. Mismas columnas que movimiento_core. Datos ficticios.';

CREATE TABLE IF NOT EXISTS {core}.consumos_tarjeta (
  consumo_id STRING COMMENT 'Identificador del consumo.',
  tarjeta_id STRING COMMENT 'Identificador interno de la tarjeta.',
  cliente_id STRING COMMENT 'Titular de la tarjeta, referencia a clientes.',
  nombre_titular STRING COMMENT 'Nombre del titular de la tarjeta. Dato personal.',
  comercio STRING COMMENT 'Nombre del comercio donde se realizó el consumo.',
  rubro STRING COMMENT 'Rubro del comercio.',
  monto DECIMAL(18,2) COMMENT 'Monto del consumo en soles.',
  fecha_hora TIMESTAMP COMMENT 'Fecha y hora del consumo.'
)
USING DELTA
COMMENT 'Consumos con tarjetas de BCP. Datos ficticios con campos personales.';
