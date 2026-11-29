CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_catalogo_contratos AS
SELECT
  contrato_id,
  MAX(producto) AS producto,
  MAX(dominio) AS dominio,
  MAX(nombre) AS nombre_contrato
FROM {catalogo_gob}.{esquema_gobierno}.contratos
GROUP BY contrato_id;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_registro_vigente AS
SELECT
  contrato_id,
  version,
  estado,
  dominio,
  producto,
  nombre,
  responsable,
  ambiente,
  vigente_desde,
  commit_sha,
  substr(commit_sha, 1, 7) AS commit_corto,
  pr_numero,
  CASE WHEN pr_numero IS NULL THEN 'Sin PR' ELSE concat('PR #', CAST(pr_numero AS STRING)) END AS pr_texto
FROM {catalogo_gob}.{esquema_gobierno}.contratos
WHERE es_vigente = true;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_activos_vigentes AS
SELECT
  contrato_id,
  version,
  ambiente,
  tabla,
  nombre_completo,
  modulo,
  frecuencia,
  array_join(insumos, ', ') AS insumos_texto,
  clasificacion_max,
  registrado_en
FROM {catalogo_gob}.{esquema_gobierno}.contrato_activos
WHERE es_vigente = true;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_ejecuciones AS
SELECT
  e.ejecucion_id,
  substr(e.ejecucion_id, 1, 8) AS ejecucion_corta,
  CAST(e.iniciado_en AS DATE) AS fecha,
  e.iniciado_en,
  e.origen,
  e.repositorio,
  e.rama,
  e.pr_numero,
  CASE WHEN e.pr_numero IS NULL THEN 'Sin PR' ELSE concat('PR #', CAST(e.pr_numero AS STRING)) END AS pr_texto,
  e.commit_sha,
  substr(e.commit_sha, 1, 7) AS commit_corto,
  e.contrato_id,
  c.producto,
  c.nombre_contrato,
  e.ambiente,
  e.version_base,
  e.version_nueva,
  CASE WHEN e.version_base IS NULL THEN concat('Nueva ', e.version_nueva) ELSE concat(e.version_base, ' a ', e.version_nueva) END AS version_cambio,
  e.resultado,
  CASE e.resultado WHEN 'APROBABLE' THEN 'Aprobable' WHEN 'BLOQUEADO' THEN 'Bloqueado' ELSE e.resultado END AS resultado_etiqueta,
  e.nivel,
  CASE e.nivel WHEN 'NIVEL_1' THEN 'Nivel 1 · producto' WHEN 'NIVEL_2' THEN 'Nivel 2 · COE' WHEN 'NIVEL_3' THEN 'Nivel 3 · COE y gobierno' WHEN 'BLOQUEADO' THEN 'Bloqueado' ELSE e.nivel END AS nivel_etiqueta,
  array_join(e.reglas_disparadas, ', ') AS reglas_disparadas_texto,
  e.dependientes,
  e.motor_version,
  e.politica_version,
  e.duracion_ms
FROM {catalogo_gob}.{esquema_gobierno}.control_ejecuciones e
LEFT JOIN {catalogo_gob}.{esquema_gobierno}.v_catalogo_contratos c
  ON e.contrato_id = c.contrato_id;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_resultados_reglas AS
SELECT
  r.ejecucion_id,
  substr(r.ejecucion_id, 1, 8) AS ejecucion_corta,
  e.iniciado_en,
  CAST(e.iniciado_en AS DATE) AS fecha,
  e.ambiente,
  c.producto,
  r.contrato_id,
  r.regla_id,
  r.estado,
  CASE r.estado WHEN 'ok' THEN 'OK' WHEN 'advertencia' THEN 'Advertencia' WHEN 'falla' THEN 'Falla' WHEN 'omitida' THEN 'Omitida' ELSE r.estado END AS estado_etiqueta,
  r.codigo,
  r.mensaje,
  r.detalle,
  r.es_evidencia_ia,
  CASE WHEN r.es_evidencia_ia THEN 'Sí' ELSE 'No' END AS evidencia_ia_etiqueta,
  r.registrado_en
FROM {catalogo_gob}.{esquema_gobierno}.control_resultados r
LEFT JOIN {catalogo_gob}.{esquema_gobierno}.control_ejecuciones e
  ON r.ejecucion_id = e.ejecucion_id
LEFT JOIN {catalogo_gob}.{esquema_gobierno}.v_catalogo_contratos c
  ON r.contrato_id = c.contrato_id;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_despliegues AS
SELECT
  d.despliegue_id,
  substr(d.despliegue_id, 1, 8) AS despliegue_corto,
  d.ambiente,
  c.producto,
  d.contrato_id,
  d.version,
  d.commit_sha,
  substr(d.commit_sha, 1, 7) AS commit_corto,
  d.pr_numero,
  CASE WHEN d.pr_numero IS NULL THEN 'Sin PR' ELSE concat('PR #', CAST(d.pr_numero AS STRING)) END AS pr_texto,
  d.recursos_crear,
  d.recursos_actualizar,
  d.recursos_borrar,
  d.resultado,
  CASE WHEN lower(d.resultado) IN ('ok', 'exito', 'success', 'succeeded') THEN 'Correcto' WHEN lower(d.resultado) IN ('falla', 'fallo', 'error', 'failed') THEN 'Fallido' ELSE d.resultado END AS resultado_etiqueta,
  d.desplegado_por,
  d.iniciado_en,
  d.terminado_en,
  unix_timestamp(d.terminado_en) - unix_timestamp(d.iniciado_en) AS duracion_segundos
FROM {catalogo_gob}.{esquema_gobierno}.despliegues d
LEFT JOIN {catalogo_gob}.{esquema_gobierno}.v_catalogo_contratos c
  ON d.contrato_id = c.contrato_id;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_calidad_ultima AS
SELECT
  q.ambiente,
  c.producto,
  q.contrato_id,
  q.version,
  q.tabla,
  q.regla,
  q.resultado,
  CASE q.resultado WHEN 'ok' THEN 'OK' WHEN 'falla' THEN 'Falla' ELSE q.resultado END AS resultado_etiqueta,
  q.valor,
  q.esperado,
  q.job_run_id,
  q.evaluado_en
FROM (
  SELECT
    x.*,
    MAX(x.evaluado_en) OVER (PARTITION BY x.ambiente, x.contrato_id, x.tabla) AS ultima_evaluacion
  FROM {catalogo_gob}.{esquema_gobierno}.calidad_resultados x
) q
LEFT JOIN {catalogo_gob}.{esquema_gobierno}.v_catalogo_contratos c
  ON q.contrato_id = c.contrato_id
WHERE q.evaluado_en = q.ultima_evaluacion;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_sync_collibra AS
SELECT
  s.sync_id,
  s.registrado_en AS sincronizado_en,
  s.direccion,
  CASE s.direccion WHEN 'uc_a_collibra' THEN 'UC a Collibra' WHEN 'collibra_a_uc' THEN 'Collibra a UC' ELSE s.direccion END AS direccion_etiqueta,
  s.activo,
  s.atributo,
  s.estado,
  CASE s.estado WHEN 'ok' THEN 'OK' WHEN 'error' THEN 'Error' WHEN 'reintento' THEN 'Reintento' WHEN 'conflicto' THEN 'Conflicto' ELSE s.estado END AS estado_etiqueta,
  s.mensaje,
  s.intento
FROM {catalogo_gob}.{esquema_collibra}.sync_log s;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_cobertura_ultima AS
SELECT
  q.ambiente,
  q.catalogo,
  q.esquema,
  q.tabla,
  concat(q.catalogo, '.', q.esquema, '.', q.tabla) AS tabla_completa,
  q.tiene_contrato,
  CASE WHEN q.tiene_contrato THEN 'Con contrato' ELSE 'Sin contrato' END AS estado_cobertura,
  q.contrato_id,
  q.evaluado_en
FROM (
  SELECT
    x.*,
    MAX(x.evaluado_en) OVER (PARTITION BY x.ambiente, x.catalogo, x.esquema, x.tabla) AS ultima_evaluacion
  FROM {catalogo_gob}.{esquema_gobierno}.cobertura x
) q
WHERE q.evaluado_en = q.ultima_evaluacion;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_resumen_producto AS
WITH pares AS (
  SELECT
    contrato_id,
    ambiente,
    MAX(producto) AS producto,
    MAX(dominio) AS dominio,
    MAX(nombre) AS nombre
  FROM {catalogo_gob}.{esquema_gobierno}.contratos
  GROUP BY contrato_id, ambiente
),
vigente AS (
  SELECT
    contrato_id,
    ambiente,
    version AS version_vigente,
    vigente_desde
  FROM {catalogo_gob}.{esquema_gobierno}.contratos
  WHERE es_vigente = true
),
ejecuciones AS (
  SELECT
    contrato_id,
    ambiente,
    SUM(CASE WHEN CAST(iniciado_en AS DATE) >= date_sub(current_date(), 30) THEN 1 ELSE 0 END) AS cambios_30d,
    SUM(CASE WHEN CAST(iniciado_en AS DATE) >= date_sub(current_date(), 30) AND resultado = 'BLOQUEADO' THEN 1 ELSE 0 END) AS bloqueados_30d,
    SUM(CASE WHEN CAST(iniciado_en AS DATE) >= date_sub(current_date(), 30) AND nivel IN ('NIVEL_2', 'NIVEL_3') THEN 1 ELSE 0 END) AS cambios_nivel_2_3_30d,
    MAX(iniciado_en) AS ultima_ejecucion,
    MAX_BY(resultado, iniciado_en) AS resultado_ultima
  FROM {catalogo_gob}.{esquema_gobierno}.control_ejecuciones
  GROUP BY contrato_id, ambiente
),
calidad AS (
  SELECT
    contrato_id,
    ambiente,
    AVG(CASE WHEN resultado = 'ok' THEN 1.0 ELSE 0.0 END) AS calidad_ok_pct
  FROM {catalogo_gob}.{esquema_gobierno}.v_calidad_ultima
  GROUP BY contrato_id, ambiente
),
sincronizacion AS (
  SELECT MAX(registrado_en) AS ultima_sincronizacion
  FROM {catalogo_gob}.{esquema_collibra}.sync_log
)
SELECT
  p.contrato_id,
  p.producto,
  p.dominio,
  p.nombre,
  p.ambiente,
  v.version_vigente,
  v.vigente_desde,
  COALESCE(e.cambios_30d, 0) AS cambios_30d,
  COALESCE(e.bloqueados_30d, 0) AS bloqueados_30d,
  COALESCE(e.cambios_nivel_2_3_30d, 0) AS cambios_nivel_2_3_30d,
  e.ultima_ejecucion,
  e.resultado_ultima,
  CASE e.resultado_ultima WHEN 'APROBABLE' THEN 'Aprobable' WHEN 'BLOQUEADO' THEN 'Bloqueado' ELSE e.resultado_ultima END AS resultado_ultima_etiqueta,
  cal.calidad_ok_pct,
  s.ultima_sincronizacion
FROM pares p
LEFT JOIN vigente v
  ON p.contrato_id = v.contrato_id AND p.ambiente = v.ambiente
LEFT JOIN ejecuciones e
  ON p.contrato_id = e.contrato_id AND p.ambiente = e.ambiente
LEFT JOIN calidad cal
  ON p.contrato_id = cal.contrato_id AND p.ambiente = cal.ambiente
CROSS JOIN sincronizacion s;

CREATE OR REPLACE VIEW {catalogo_gob}.{esquema_gobierno}.v_aprobaciones_pendientes AS
SELECT
  e.pr_numero,
  CASE WHEN e.pr_numero IS NULL THEN 'Sin PR' ELSE concat('PR #', CAST(e.pr_numero AS STRING)) END AS pr_texto,
  e.commit_sha,
  substr(e.commit_sha, 1, 7) AS commit_corto,
  e.contrato_id,
  c.producto,
  e.ambiente,
  e.nivel,
  CASE e.nivel WHEN 'NIVEL_1' THEN 'Nivel 1 · producto' WHEN 'NIVEL_2' THEN 'Nivel 2 · COE' WHEN 'NIVEL_3' THEN 'Nivel 3 · COE y gobierno' ELSE e.nivel END AS nivel_etiqueta,
  MAX(e.iniciado_en) AS ultima_ejecucion
FROM {catalogo_gob}.{esquema_gobierno}.control_ejecuciones e
LEFT JOIN {catalogo_gob}.{esquema_gobierno}.v_catalogo_contratos c
  ON e.contrato_id = c.contrato_id
WHERE e.resultado = 'APROBABLE'
  AND e.nivel IN ('NIVEL_1', 'NIVEL_2', 'NIVEL_3')
  AND NOT EXISTS (
    SELECT 1
    FROM {catalogo_gob}.{esquema_gobierno}.aprobaciones a
    WHERE a.pr_numero = e.pr_numero
      AND a.commit_sha = e.commit_sha
      AND a.nivel = e.nivel
  )
GROUP BY e.pr_numero, e.commit_sha, e.contrato_id, c.producto, e.ambiente, e.nivel;
