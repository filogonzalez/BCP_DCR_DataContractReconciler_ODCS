-- Mock de Collibra: activos de negocio, glosario, activos técnicos y bitácora de sincronización.
CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_collibra}.activos_negocio (
  producto STRING COMMENT 'Producto de datos del activo.',
  tabla STRING COMMENT 'Tabla del activo.',
  columna STRING COMMENT 'Columna del activo. Nulo significa fila a nivel de tabla.',
  dominio STRING COMMENT 'Dominio de negocio. Lo escribe la sincronización de Collibra.',
  responsable STRING COMMENT 'Responsable del activo. Lo escribe la sincronización de Collibra.',
  steward STRING COMMENT 'Steward del activo. Lo escribe la sincronización de Collibra.',
  terminos ARRAY<STRING> COMMENT 'Términos del glosario asociados. Lo escribe la sincronización de Collibra.',
  clasificacion STRING COMMENT 'Clasificación declarada en Collibra. Las diferencias con el contrato se registran como conflicto.',
  certificacion STRING COMMENT 'Estado de certificación del activo.',
  descripcion_negocio STRING COMMENT 'Descripción de negocio del activo.',
  aprobado BOOLEAN COMMENT 'Indica si el atributo fue aprobado por el steward. Los no aprobados no se sincronizan.',
  actualizado_en TIMESTAMP COMMENT 'Momento de la última actualización en Collibra.'
)
USING DELTA
COMMENT 'Activos de negocio del mock de Collibra. Datos ficticios.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_collibra}.glosario (
  termino STRING COMMENT 'Término del glosario de negocio.',
  definicion STRING COMMENT 'Definición del término.',
  dominio STRING COMMENT 'Dominio de negocio del término.'
)
USING DELTA
COMMENT 'Glosario de negocio del mock de Collibra.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_collibra}.activos_tecnicos (
  nombre_completo STRING COMMENT 'Nombre completo de la tabla, catálogo.esquema.tabla.',
  tipo STRING COMMENT 'Tipo de activo técnico.',
  columnas STRING COMMENT 'Columnas del activo en formato JSON.',
  etiquetas STRING COMMENT 'Etiquetas de Unity Catalog del activo en formato JSON.',
  insumos ARRAY<STRING> COMMENT 'Insumos declarados del activo.',
  sincronizado_en TIMESTAMP COMMENT 'Momento de la última sincronización.'
)
USING DELTA
COMMENT 'Activos técnicos sincronizados desde Unity Catalog hacia el mock de Collibra.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_collibra}.sync_log (
  sync_id STRING COMMENT 'Identificador de la sincronización.',
  direccion STRING COMMENT 'Dirección: uc_a_collibra o collibra_a_uc.',
  activo STRING COMMENT 'Activo sincronizado.',
  atributo STRING COMMENT 'Atributo sincronizado.',
  estado STRING COMMENT 'Estado: ok, error, reintento o conflicto.',
  mensaje STRING COMMENT 'Mensaje del resultado. Los conflictos no sobrescriben valores.',
  intento INT COMMENT 'Número de intento.',
  registrado_en TIMESTAMP COMMENT 'Momento del registro.'
)
USING DELTA
COMMENT 'Bitácora de sincronización del mock de Collibra.';
