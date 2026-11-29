# Tableros de contratos de datos

Este documento describe los dos tableros AI/BI (Lakeview), las vistas de gobierno que los alimentan, las consultas de cada conjunto de datos para probar antes de desplegar, y cómo se enlaza Genie.

## Qué responde cada tablero

### Contratos de datos (`dashboards/contratos_datos.lvdash.json`)

Tablero de gobierno. Lee solo las vistas del esquema de gobierno (`bcp_gob_gobierno`, en el catálogo físico del ambiente).

- Página **Resumen**: qué versión está vigente por producto y ambiente, cuántos cambios hubo en los últimos 30 días, cuántos se bloquearon, cuántos requirieron aprobación de nivel 2 o 3, la calidad de la última corrida y la última sincronización con Collibra. Incluye las ejecuciones del control por nivel en las últimas 12 semanas y la tabla de cambios recientes.
- Página **Detalle**: resultados de cada regla, despliegues, calidad de la última corrida, registro de sincronización con Collibra y cobertura de tablas. Las tablas sin contrato aparecen primero, con estado "Sin contrato".

Los filtros de producto y ambiente están en cada página. Un filtro solo afecta a los conjuntos de datos que contienen ese campo; el registro de Collibra y la cobertura no tienen producto, así que no se filtran por producto.

### Saldos por agencia (`dashboards/saldos_por_agencia.lvdash.json`)

Tablero de negocio sobre `saldo_diario` (producto de `cuentas_saldos`). Muestra el saldo total del último día disponible por moneda, la serie diaria de los últimos 60 días, las 12 agencias con mayor saldo en PEN y la tabla de agencia por moneda.

Su función adicional es dejar linaje hacia `saldo_diario`, para que el tablero aparezca como dependiente en el análisis de impacto del contrato.

Limitaciones de esta iteración:

- Los nombres de agencia vienen de `core.agencias`. En cada ambiente el esquema se llama `bcp_dev_core` o `bcp_pre_core`, y un conjunto de datos no puede fijar ese prefijo sin depender del ambiente. Por eso el tablero solo consulta `saldo_diario` y muestra `agencia_id`. El tablero incluye una nota que lo indica.
- Los saldos de PEN y USD no se suman entre sí. Por eso hay un KPI por moneda, la serie se separa por moneda y el gráfico de agencias muestra solo PEN.

## Vistas de gobierno (`sql/vistas/01_vistas_gobierno.sql`)

| Vista | Fuente | Uso |
|---|---|---|
| `v_catalogo_contratos` | `contratos` | Auxiliar: producto, dominio y nombre por `contrato_id`. |
| `v_registro_vigente` | `contratos` (`es_vigente`) | Versión vigente por contrato y ambiente. |
| `v_activos_vigentes` | `contrato_activos` (`es_vigente`) | Tablas declaradas por cada contrato y sus insumos en texto. |
| `v_ejecuciones` | `control_ejecuciones` | Una fila por ejecución del control, con ids cortos y niveles en español. |
| `v_resultados_reglas` | `control_resultados` | Resultado de cada regla por ejecución. |
| `v_aprobaciones_pendientes` | `control_ejecuciones`, `aprobaciones` | Cambios aprobables sin la aprobación de su nivel. |
| `v_despliegues` | `despliegues` | Despliegues por ambiente y recursos. |
| `v_calidad_ultima` | `calidad_resultados` | Calidad de la última evaluación de cada tabla. |
| `v_sync_collibra` | `collibra_mock.sync_log` | Registro de sincronización con Collibra. |
| `v_cobertura_ultima` | `cobertura` | Cobertura de cada tabla en su última evaluación. |
| `v_resumen_producto` | `contratos`, `control_ejecuciones`, `v_calidad_ultima`, `sync_log` | Una fila por contrato y ambiente. Alimenta los KPI. |

Las etiquetas de nivel son: "Nivel 1 · producto", "Nivel 2 · COE", "Nivel 3 · COE y gobierno" y "Bloqueado".

## Conjuntos de datos y consultas a probar

Antes de desplegar, ejecuta cada consulta con el catálogo y el esquema de gobierno (`USE CATALOG` con el catálogo físico de `BCP_CATALOGO` y `USE SCHEMA bcp_gob_gobierno;`). Las consultas de los tableros usan solo nombres de tabla o vista, sin prefijo.

Tablero **Contratos de datos**:

| Conjunto de datos | Vista | Dónde se usa |
|---|---|---|
| `ds_resumen` | `v_resumen_producto` | KPI de la página Resumen y filtros de producto y ambiente. |
| `ds_cambios_semana` | `v_ejecuciones` | Gráfico de barras por nivel y semana. |
| `ds_cambios_recientes` | `v_ejecuciones` | Tabla de cambios recientes. |
| `ds_reglas` | `v_resultados_reglas` | Tabla de resultados de reglas (Detalle). |
| `ds_despliegues` | `v_despliegues` | Tabla de despliegues (Detalle). |
| `ds_calidad` | `v_calidad_ultima` | Tabla de calidad (Detalle). |
| `ds_sync` | `v_sync_collibra` | Tabla de sincronización con Collibra (Detalle). |
| `ds_cobertura` | `v_cobertura_ultima` | Tabla de cobertura (Detalle). |

Consultas:

```sql
-- ds_resumen
SELECT contrato_id, producto, ambiente, nombre, version_vigente, vigente_desde, cambios_30d, bloqueados_30d, cambios_nivel_2_3_30d, calidad_ok_pct, ultima_sincronizacion
FROM v_resumen_producto
```

```sql
-- ds_cambios_semana
SELECT CAST(DATE_TRUNC('WEEK', iniciado_en) AS DATE) AS semana, nivel_etiqueta, producto, ambiente, COUNT(*) AS ejecuciones
FROM v_ejecuciones
WHERE CAST(iniciado_en AS DATE) >= date_sub(current_date(), 84)
GROUP BY semana, nivel_etiqueta, producto, ambiente
ORDER BY semana
```

```sql
-- ds_cambios_recientes
SELECT fecha, contrato_id, producto, ambiente, version_cambio, nivel_etiqueta, resultado_etiqueta, reglas_disparadas_texto, commit_corto, pr_texto, iniciado_en
FROM v_ejecuciones
ORDER BY iniciado_en DESC
LIMIT 50
```

```sql
-- ds_reglas
SELECT ejecucion_corta, iniciado_en, contrato_id, producto, ambiente, regla_id, estado_etiqueta, codigo, mensaje, evidencia_ia_etiqueta
FROM v_resultados_reglas
ORDER BY iniciado_en DESC, regla_id
LIMIT 200
```

```sql
-- ds_despliegues
SELECT despliegue_corto, iniciado_en, ambiente, producto, contrato_id, version, commit_corto, pr_texto, recursos_crear, recursos_actualizar, recursos_borrar, resultado_etiqueta, desplegado_por, duracion_segundos
FROM v_despliegues
ORDER BY iniciado_en DESC
LIMIT 100
```

```sql
-- ds_calidad
SELECT ambiente, producto, contrato_id, version, tabla, regla, resultado_etiqueta, valor, esperado, evaluado_en
FROM v_calidad_ultima
ORDER BY contrato_id, tabla, regla
```

```sql
-- ds_sync
SELECT sincronizado_en, direccion_etiqueta, activo, atributo, estado_etiqueta, mensaje, intento
FROM v_sync_collibra
ORDER BY sincronizado_en DESC
LIMIT 100
```

```sql
-- ds_cobertura
SELECT ambiente, tabla_completa, estado_cobertura, tiene_contrato, contrato_id, evaluado_en
FROM v_cobertura_ultima
ORDER BY tiene_contrato, tabla_completa
```

Tablero **Saldos por agencia** (todas sobre `saldo_diario`, esquema `cuentas_saldos`):

```sql
-- ds_kpi_pen
SELECT SUM(saldo_cierre) AS saldo_total
FROM saldo_diario
WHERE fecha = (SELECT MAX(fecha) FROM saldo_diario)
AND moneda = 'PEN'
```

```sql
-- ds_kpi_usd
SELECT SUM(saldo_cierre) AS saldo_total
FROM saldo_diario
WHERE fecha = (SELECT MAX(fecha) FROM saldo_diario)
AND moneda = 'USD'
```

```sql
-- ds_saldo_dia
SELECT fecha, moneda, SUM(saldo_cierre) AS saldo_total
FROM saldo_diario
WHERE fecha >= date_sub(current_date(), 60)
GROUP BY fecha, moneda
ORDER BY fecha
```

```sql
-- ds_top_agencias_pen
SELECT agencia_id, SUM(saldo_cierre) AS saldo_total
FROM saldo_diario
WHERE fecha = (SELECT MAX(fecha) FROM saldo_diario)
AND moneda = 'PEN'
GROUP BY agencia_id
ORDER BY saldo_total DESC
LIMIT 12
```

```sql
-- ds_agencia_moneda
SELECT agencia_id, moneda, COUNT(DISTINCT cuenta_id) AS num_cuentas, SUM(saldo_cierre) AS saldo_total
FROM saldo_diario
WHERE fecha = (SELECT MAX(fecha) FROM saldo_diario)
GROUP BY agencia_id, moneda
ORDER BY agencia_id, moneda
```

Consultas de ejemplo de Genie: viven en `genie/espacio.yaml` (clave `sql_ejemplo`) con los marcadores `{catalogo}.{esquema_gobierno}.<vista>`. Para probarlas, reemplace los marcadores por el catálogo y el esquema de gobierno del ambiente. Son cuatro: por qué se bloqueó el último cambio de un contrato, qué contratos usan una tabla como insumo, qué cambió esta semana y cuántos cambios de nivel 2 y 3 hubo por contrato en 30 días.

## Cómo se enlaza Genie

- El espacio se describe en `genie/espacio.yaml`: título, descripción, las diez vistas de gobierno con su descripción, configuración por columna (descripción, sinónimos, coincidencia de valores y columnas ocultas), una unión (`v_ejecuciones` con `v_resultados_reglas` por `ejecucion_id`), instrucciones con las secciones canónicas, preguntas de ejemplo y consultas de ejemplo.
- `python -m contratos generar` lo convierte en `resources/generados/genie_contratos.yml`, el recurso `genie_spaces.contratos_preguntas` del bundle. El catálogo y el esquema quedan como `${var.catalogo}` y `${var.esquema_gobierno}`, así que el archivo no lleva el nombre del catálogo físico. Los ids son el md5 del contenido: el mismo archivo de entrada produce siempre el mismo recurso.
- En `dashboards/contratos_datos.lvdash.json`, `uiSettings.genieSpace.overrideId` vale `${resources.genie_spaces.contratos_preguntas.id}`. El bundle lo resuelve al desplegar y crea primero el espacio, después el tablero. No hay pasos manuales.
- El bundle publica los dos tableros al desplegar. Cada target tiene su espacio y su tablero, con el prefijo del target en el nombre (por ejemplo `[dev] Contratos de datos · preguntas`).
- El tablero de saldos no tiene enlace a Genie.

## Notas de diseño

- Los KPI de versión vigente y de última sincronización usan `MAX_BY` y `MAX` sobre medidas del conjunto de datos. Dentro de un filtro, la versión mostrada es la vigente más reciente del alcance.
- La sincronización con Collibra es global: el registro no tiene una clave de producto confiable, así que el KPI muestra la última sincronización de todo el registro.
- La calidad de la última corrida es el promedio, por contrato y ambiente, de las reglas de calidad en OK de su última evaluación (valor entre 0 y 1).
