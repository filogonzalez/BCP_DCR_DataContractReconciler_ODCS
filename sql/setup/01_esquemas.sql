-- Esquemas del producto de datos de BCP (Peru). Datos ficticios. El catalogo fisico ya existe y no se crea aqui.
CREATE SCHEMA IF NOT EXISTS {core} COMMENT 'Fuentes del núcleo bancario de BCP (datos ficticios).';
CREATE SCHEMA IF NOT EXISTS {cuentas_saldos} COMMENT 'Productos de saldos y movimientos de cuentas. Las tablas las gestionan los contratos de datos.';
CREATE SCHEMA IF NOT EXISTS {tarjetas_consumos} COMMENT 'Productos de consumos de tarjetas. Las tablas las gestionan los contratos de datos.';
CREATE SCHEMA IF NOT EXISTS {riesgo} COMMENT 'Consumidores de riesgo. Fuera de contrato.';
