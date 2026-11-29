-- Tablas de evidencia y registro de contratos de datos.
CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.contratos (
  contrato_id STRING COMMENT 'Identificador del contrato de datos.',
  version STRING COMMENT 'Versión semántica del contrato.',
  estado STRING COMMENT 'Estado del contrato: activo, reemplazado o retirado.',
  dominio STRING COMMENT 'Dominio de negocio del contrato.',
  producto STRING COMMENT 'Producto de datos al que pertenece el contrato.',
  nombre STRING COMMENT 'Nombre legible del contrato.',
  responsable STRING COMMENT 'Responsable del contrato.',
  yaml STRING COMMENT 'Contenido completo del contrato en formato YAML.',
  hash_contenido STRING COMMENT 'Huella del contenido del contrato.',
  commit_sha STRING COMMENT 'Commit donde se registró la versión.',
  pr_numero INT COMMENT 'Número de la solicitud de cambio que registró la versión.',
  ambiente STRING COMMENT 'Ambiente donde está vigente la versión: local, dev o pre.',
  vigente_desde TIMESTAMP COMMENT 'Inicio de la vigencia de la versión.',
  vigente_hasta TIMESTAMP COMMENT 'Fin de la vigencia de la versión. Nulo si sigue vigente.',
  es_vigente BOOLEAN COMMENT 'Indica si es la versión vigente en el ambiente.'
)
USING DELTA
COMMENT 'Registro histórico de versiones de contratos de datos por ambiente.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.contrato_activos (
  contrato_id STRING COMMENT 'Identificador del contrato.',
  version STRING COMMENT 'Versión del contrato que define el activo.',
  ambiente STRING COMMENT 'Ambiente del activo: local, dev o pre.',
  tabla STRING COMMENT 'Nombre de la tabla gestionada por el contrato.',
  nombre_completo STRING COMMENT 'Nombre completo de la tabla, catálogo.esquema.tabla.',
  modulo STRING COMMENT 'Módulo de negocio de la tabla.',
  frecuencia STRING COMMENT 'Frecuencia de actualización de la tabla.',
  insumos ARRAY<STRING> COMMENT 'Tablas de entrada declaradas en el contrato.',
  clasificacion_max STRING COMMENT 'Clasificación más alta entre las columnas de la tabla.',
  es_vigente BOOLEAN COMMENT 'Indica si el activo pertenece a la versión vigente.',
  registrado_en TIMESTAMP COMMENT 'Momento en que se registró el activo.'
)
USING DELTA
COMMENT 'Activos de datos declarados por cada versión de contrato.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.control_ejecuciones (
  ejecucion_id STRING COMMENT 'Identificador de la ejecución del control.',
  origen STRING COMMENT 'Origen de la ejecución: pr, local o despliegue.',
  repositorio STRING COMMENT 'Repositorio donde se ejecutó el control.',
  pr_numero INT COMMENT 'Número de la solicitud de cambio evaluada.',
  commit_sha STRING COMMENT 'Commit evaluado.',
  rama STRING COMMENT 'Rama evaluada.',
  contrato_id STRING COMMENT 'Contrato evaluado.',
  version_base STRING COMMENT 'Versión base del contrato.',
  version_nueva STRING COMMENT 'Versión propuesta del contrato.',
  resultado STRING COMMENT 'Resultado global: APROBABLE o BLOQUEADO.',
  nivel STRING COMMENT 'Nivel de aprobación requerido: BLOQUEADO, NIVEL_3, NIVEL_2 o NIVEL_1.',
  reglas_disparadas ARRAY<STRING> COMMENT 'Reglas que generaron bloqueo o advertencia.',
  dependientes INT COMMENT 'Número de activos dependientes afectados.',
  motor_version STRING COMMENT 'Versión del motor de contratos.',
  politica_version INT COMMENT 'Versión de las políticas usadas.',
  ambiente STRING COMMENT 'Ambiente de la ejecución: local, dev o pre.',
  duracion_ms BIGINT COMMENT 'Duración de la ejecución en milisegundos.',
  iniciado_en TIMESTAMP COMMENT 'Momento de inicio de la ejecución.'
)
USING DELTA
COMMENT 'Ejecuciones del control de contratos sobre cada cambio.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.control_resultados (
  ejecucion_id STRING COMMENT 'Identificador de la ejecución del control.',
  contrato_id STRING COMMENT 'Contrato evaluado.',
  regla_id STRING COMMENT 'Identificador de la regla evaluada.',
  estado STRING COMMENT 'Estado de la regla: ok, advertencia, falla u omitida.',
  codigo STRING COMMENT 'Código de falla, por ejemplo B03.',
  mensaje STRING COMMENT 'Mensaje legible del resultado.',
  detalle STRING COMMENT 'Detalle adicional en formato JSON.',
  es_evidencia_ia BOOLEAN COMMENT 'Indica si el resultado es evidencia de IA. La IA no decide niveles.',
  registrado_en TIMESTAMP COMMENT 'Momento de registro del resultado.'
)
USING DELTA
COMMENT 'Resultado de cada regla del control de contratos.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.aprobaciones (
  pr_numero INT COMMENT 'Número de la solicitud de cambio.',
  commit_sha STRING COMMENT 'Commit aprobado.',
  rol STRING COMMENT 'Rol que aprueba.',
  usuario STRING COMMENT 'Usuario que aprueba.',
  nivel STRING COMMENT 'Nivel de aprobación otorgado.',
  modo_demo BOOLEAN COMMENT 'Indica si la aprobación se registró en modo demo.',
  aprobado_en TIMESTAMP COMMENT 'Momento de la aprobación.'
)
USING DELTA
COMMENT 'Aprobaciones registradas por nivel sobre cada commit de una solicitud de cambio.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.excepciones (
  excepcion_id STRING COMMENT 'Identificador de la excepción.',
  contrato_id STRING COMMENT 'Contrato al que aplica la excepción.',
  regla_codigo STRING COMMENT 'Código de la regla que se exceptúa.',
  motivo STRING COMMENT 'Motivo de la excepción.',
  aprobado_por STRING COMMENT 'Persona que aprobó la excepción.',
  aprobado_en DATE COMMENT 'Fecha de aprobación de la excepción.',
  vence_en DATE COMMENT 'Fecha de vencimiento de la excepción.',
  activa BOOLEAN COMMENT 'Indica si la excepción sigue activa.',
  registrado_en TIMESTAMP COMMENT 'Momento de registro de la excepción.'
)
USING DELTA
COMMENT 'Excepciones vigentes a reglas del control de contratos.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.despliegues (
  despliegue_id STRING COMMENT 'Identificador del despliegue.',
  ambiente STRING COMMENT 'Ambiente desplegado: local, dev o pre.',
  commit_sha STRING COMMENT 'Commit desplegado.',
  pr_numero INT COMMENT 'Número de la solicitud de cambio desplegada.',
  contrato_id STRING COMMENT 'Contrato desplegado.',
  version STRING COMMENT 'Versión desplegada.',
  recursos_crear INT COMMENT 'Número de recursos creados.',
  recursos_actualizar INT COMMENT 'Número de recursos actualizados.',
  recursos_borrar INT COMMENT 'Número de recursos borrados.',
  resultado STRING COMMENT 'Resultado del despliegue.',
  run_ids ARRAY<BIGINT> COMMENT 'Identificadores de las ejecuciones de jobs disparadas.',
  desplegado_por STRING COMMENT 'Usuario o servicio que desplegó.',
  iniciado_en TIMESTAMP COMMENT 'Momento de inicio del despliegue.',
  terminado_en TIMESTAMP COMMENT 'Momento de término del despliegue.'
)
USING DELTA
COMMENT 'Despliegues de contratos por ambiente.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.calidad_resultados (
  ejecucion_calidad_id STRING COMMENT 'Identificador de la evaluación de calidad.',
  ambiente STRING COMMENT 'Ambiente evaluado: local, dev o pre.',
  contrato_id STRING COMMENT 'Contrato evaluado.',
  version STRING COMMENT 'Versión del contrato evaluada.',
  tabla STRING COMMENT 'Tabla evaluada.',
  regla STRING COMMENT 'Regla de calidad evaluada, según la descripción del contrato.',
  resultado STRING COMMENT 'Resultado de la regla: ok o falla.',
  valor DOUBLE COMMENT 'Valor observado por la regla.',
  esperado STRING COMMENT 'Valor esperado por la regla.',
  job_run_id BIGINT COMMENT 'Identificador de la ejecución del job que evaluó la regla.',
  evaluado_en TIMESTAMP COMMENT 'Momento de la evaluación.'
)
USING DELTA
COMMENT 'Resultados de las reglas de calidad de los contratos.';

CREATE TABLE IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}.cobertura (
  ambiente STRING COMMENT 'Ambiente evaluado: local, dev o pre.',
  catalogo STRING COMMENT 'Catálogo de la tabla.',
  esquema STRING COMMENT 'Esquema de la tabla.',
  tabla STRING COMMENT 'Nombre de la tabla.',
  tiene_contrato BOOLEAN COMMENT 'Indica si la tabla tiene contrato de datos.',
  contrato_id STRING COMMENT 'Contrato que cubre la tabla, si existe.',
  evaluado_en TIMESTAMP COMMENT 'Momento de la evaluación de cobertura.'
)
USING DELTA
COMMENT 'Cobertura de contratos sobre las tablas de los productos de datos.';
