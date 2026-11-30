# Interfaz técnica

Shared technical contract for every component of this repository: names, data model, contract format, policies, engine CLI, generator, bundle, CI/CD and observability. Changes to this file go through a pull request like any contract.

## 0. Development rules

- Python 3.12 with PyYAML, jsonschema and databricks-sdk. Tests use the standard library: `PYTHONPATH=src python -m unittest discover -s tests -t .`
- Never build SQL with f-strings. Use named parameter markers (`:nombre`) and `IDENTIFIER(:tabla)`, or the helpers `contratos.sqlutil.ident()` and `contratos.sqlutil.literal()` on validated identifiers.
- Never hardcode a physical catalog, schema or three-part table name. Physical names come from `config/ambientes.yaml` through `contratos.contexto.Contexto`; the physical catalog arrives only through the `BCP_CATALOGO` environment variable. Contracts and SQL files use logical names and placeholders (section 4).
- Use `logging` or `sys.stdout.write` for output.
- Customer-facing text (PR comments, messages, dashboard titles, notebook prose, job descriptions) is Spanish, with no em dash, no en dash and no tilde used as an approximation sign.
- Determinism: same inputs give byte-identical outputs (sorted keys, stable ordering, no timestamps or SHAs inside generated config).

## 1. Components

| Component | Paths |
|---|---|
| Contracts, policies, configuration and scenarios | `contratos/`, `politicas/`, `config/`, `tests/escenarios/`, `vendor/` |
| Engine | `src/contratos/**`, `tests/motor/**` |
| Data | `sql/setup/**`, `sql/gobierno/**`, `sql/consumidores/**`, `transformaciones/**` |
| Bundle | `databricks.yml`, `resources/base/**`, `jobs/**`, `notebooks/**` |
| CI/CD | `.github/workflows/**`, `scripts/ci/**`, `tests/ci/**`, `docs/CICD.md` |
| Observability | `sql/vistas/**`, `dashboards/**`, `genie/**`, `docs/TABLEROS.md` |

## 2. Environments and names

`config/ambientes.yaml` is the source. There are two kinds of names. Only the logical ones may appear in contracts, PR comments, dashboards, logs and docs.

- **Logical:** product catalog `bcp_dev` (dev and local) or `bcp_pre` (pre). Schemas `core`, `cuentas_saldos`, `tarjetas_consumos`, `riesgo`. Governance schemas `bcp_gob_gobierno` and `bcp_gob_collibra_mock`.
- **Physical:** the one Unity Catalog catalog that exists (we cannot create catalogs). Its name is never written in a file. It arrives at runtime in the env var `BCP_CATALOGO` (CI secret, masked in logs) and in the bundle variable `catalogo`. Without it the engine stops with a configuration error, unless the command runs with `--sin-databricks` or the caller passes `permitir_sin_entorno=True`, which falls back to the literal `catalogo_local`.

Resolved names:

| Thing | local | dev | pre |
|---|---|---|---|
| Logical product catalog (contracts, logs, dashboards) | bcp_dev | bcp_dev | bcp_pre |
| Physical catalog | `BCP_CATALOGO` | `BCP_CATALOGO` | `BCP_CATALOGO` |
| Physical schema prefix `prefijo_esquema` | bcp_dev_ | bcp_dev_ | bcp_pre_ |
| Physical product schemas | bcp_dev_core, bcp_dev_cuentas_saldos, bcp_dev_tarjetas_consumos, bcp_dev_riesgo | same as local | bcp_pre_core, bcp_pre_cuentas_saldos, bcp_pre_tarjetas_consumos, bcp_pre_riesgo |

Governance schemas are shared by all environments and have no prefix: `bcp_gob_gobierno` and `bcp_gob_collibra_mock`, in the same physical catalog.

Physical full name: `<catalogo fisico>.<prefijo_esquema><esquema logico>.<tabla>`. For example, table `cuentas` of schema `core` in dev is `<catalogo fisico>.bcp_dev_core.cuentas`.

Evidence rows always carry `ambiente` (`local`, `dev`, `pre`). The job scripts log the logical catalog (`catalogo_logico`), never the physical one.

Groups (account level, may not exist; code must degrade to a warning): `gr_cuentas_saldos_lectura`, `gr_tarjetas_consumos_lectura`, `gr_datos_sensibles`.

Unity Catalog tag keys (no dots, dashes, commas, equals, slashes or colons allowed in keys):
`bcp_producto`, `bcp_modulo`, `bcp_contrato_id`, `bcp_contrato_version`, `bcp_frecuencia`, `bcp_clasificacion`, `bcp_dato_personal`, `bcp_dominio`, `bcp_certificacion`, `bcp_generado_por` (value `contratos`). Every Unity Catalog tag key carries the `bcp_` prefix because governed tag keys are account-wide and a shared metastore already defines common keys such as `dominio`. Job tags (generated jobs) keep short keys.
Certification: try system tag `system.certification_status` = `certified`; if not permitted, tag `bcp_certificacion` = `certificado`.

## 3. Data model

### 3.1 Sources, schema `core` (placeholder `{core}`; owned by B; dummy data, deterministic)

| Table | Columns | Tags |
|---|---|---|
| `agencias` | agencia_id STRING, nombre STRING, region STRING | bcp_frecuencia=mensual |
| `clientes` | cliente_id STRING, nombre_completo STRING, documento_identidad STRING, email STRING, telefono STRING, segmento STRING, fecha_alta DATE | bcp_frecuencia=diaria, dato_personal=true on the 4 PII columns |
| `cuentas` | cuenta_id STRING, cliente_id STRING, tipo_cuenta STRING (ahorros, corriente), moneda STRING (PEN, USD), agencia_id STRING, fecha_apertura DATE, saldo_inicial DECIMAL(18,2), estado STRING | bcp_frecuencia=diaria |
| `movimiento_core` | movimiento_id STRING, cuenta_id STRING, fecha_hora TIMESTAMP, fecha_proceso DATE, monto DECIMAL(18,2), tipo STRING (abono, cargo), canal STRING | bcp_frecuencia=diaria (batch 05:00) |
| `movimiento_intradia` | same columns as movimiento_core | bcp_frecuencia=horaria |
| `consumos_tarjeta` | consumo_id STRING, tarjeta_id STRING, cliente_id STRING, nombre_titular STRING, comercio STRING, rubro STRING, monto DECIMAL(18,2), fecha_hora TIMESTAMP | bcp_frecuencia=diaria |

Volumes: 12 agencias (Lima, Arequipa, Trujillo, Cusco, Piura, Chiclayo, Ica, Huancayo, Tacna, Puno, Iquitos, Cajamarca), 1,500 clientes, 2,000 cuentas, 60 days of movimiento_core (about 240k rows), last 3 days of movimiento_intradia, 60 days of consumos_tarjeta (about 70k rows). Dates relative to `current_date()`.

### 3.2 Products (tables created by `contratos aplicar` from the contract; loaded by transformations)

- `{catalogo}.cuentas_saldos.saldo_diario`, `movimiento_diario` (contract v1.3.0). Scenario A adds `saldo_prom_mensual` (mes DATE, cuenta_id STRING, saldo_promedio DECIMAL(18,2)).
- `{catalogo}.cuentas_saldos.tmp_conciliacion`: a table WITHOUT contract (created by B's setup) so coverage shows a gap.
- `{catalogo}.tarjetas_consumos.consumo_diario` (fecha DATE, tarjeta_id STRING, cliente_id STRING, nombre_titular STRING [PII, masked], total_consumo DECIMAL(18,2), num_consumos BIGINT) and `consumo_por_comercio` (fecha DATE, rubro STRING, comercio STRING, total_consumo DECIMAL(18,2), num_consumos BIGINT). Onboarded by the tarjetas scenario.
- `{catalogo}.riesgo.exposicion_diaria` (fecha DATE, agencia_id STRING, saldo_total DECIMAL(20,2), num_cuentas BIGINT): built by the consumer job from saldo_diario. Not contract-managed. Exists so lineage shows a dependent.

### 3.3 Governance, schema `bcp_gob_gobierno` (placeholder `{catalogo_gob}.{esquema_gobierno}`; DDL in `sql/gobierno/`, owned by B)

```
contratos(contrato_id STRING, version STRING, estado STRING, dominio STRING, producto STRING, nombre STRING,
          responsable STRING, yaml STRING, hash_contenido STRING, commit_sha STRING, pr_numero INT,
          ambiente STRING, vigente_desde TIMESTAMP, vigente_hasta TIMESTAMP, es_vigente BOOLEAN)
contrato_activos(contrato_id STRING, version STRING, ambiente STRING, tabla STRING, nombre_completo STRING,
          modulo STRING, frecuencia STRING, insumos ARRAY<STRING>, clasificacion_max STRING, es_vigente BOOLEAN,
          registrado_en TIMESTAMP)
control_ejecuciones(ejecucion_id STRING, origen STRING, repositorio STRING, pr_numero INT, commit_sha STRING,
          rama STRING, contrato_id STRING, version_base STRING, version_nueva STRING, resultado STRING, nivel STRING,
          reglas_disparadas ARRAY<STRING>, dependientes INT, motor_version STRING, politica_version INT,
          ambiente STRING, duracion_ms BIGINT, iniciado_en TIMESTAMP)
control_resultados(ejecucion_id STRING, contrato_id STRING, regla_id STRING, estado STRING, codigo STRING,
          mensaje STRING, detalle STRING, es_evidencia_ia BOOLEAN, registrado_en TIMESTAMP)
aprobaciones(pr_numero INT, commit_sha STRING, rol STRING, usuario STRING, nivel STRING, modo_demo BOOLEAN,
          aprobado_en TIMESTAMP)
excepciones(excepcion_id STRING, contrato_id STRING, regla_codigo STRING, motivo STRING, aprobado_por STRING,
          aprobado_en DATE, vence_en DATE, activa BOOLEAN, registrado_en TIMESTAMP)
despliegues(despliegue_id STRING, ambiente STRING, commit_sha STRING, pr_numero INT, contrato_id STRING,
          version STRING, recursos_crear INT, recursos_actualizar INT, recursos_borrar INT, resultado STRING,
          run_ids ARRAY<BIGINT>, desplegado_por STRING, iniciado_en TIMESTAMP, terminado_en TIMESTAMP)
calidad_resultados(ejecucion_calidad_id STRING, ambiente STRING, contrato_id STRING, version STRING,
          tabla STRING, regla STRING, resultado STRING, valor DOUBLE, esperado STRING, job_run_id BIGINT,
          evaluado_en TIMESTAMP)
cobertura(ambiente STRING, catalogo STRING, esquema STRING, tabla STRING, tiene_contrato BOOLEAN,
          contrato_id STRING, evaluado_en TIMESTAMP)
```
Allowed values: `estado` in contratos: activo, reemplazado, retirado. `resultado` in control_ejecuciones: APROBABLE, BLOQUEADO. `nivel`: BLOQUEADO, NIVEL_3, NIVEL_2, NIVEL_1. `estado` in control_resultados: ok, advertencia, falla, omitida. `resultado` in calidad_resultados: ok, falla.
Mask function (created by `contratos aplicar`): `{catalogo_gob}.{esquema_gobierno}.mascara_parcial(valor STRING) RETURNS STRING`: returns the value when `is_account_group_member('gr_datos_sensibles')`, else first character plus `***`.

### 3.4 Collibra mock, schema `bcp_gob_collibra_mock` (placeholder `{catalogo_gob}.{esquema_collibra}`; DDL and seed owned by B)

```
activos_negocio(producto STRING, tabla STRING, columna STRING, dominio STRING, responsable STRING, steward STRING,
          terminos ARRAY<STRING>, clasificacion STRING, certificacion STRING, descripcion_negocio STRING,
          aprobado BOOLEAN, actualizado_en TIMESTAMP)          -- columna NULL means table-level row
glosario(termino STRING, definicion STRING, dominio STRING)
activos_tecnicos(nombre_completo STRING, tipo STRING, columnas STRING, etiquetas STRING,
          insumos ARRAY<STRING>, sincronizado_en TIMESTAMP)  -- columnas and etiquetas are JSON strings
sync_log(sync_id STRING, direccion STRING, activo STRING, atributo STRING, estado STRING, mensaje STRING,
          intento INT, registrado_en TIMESTAMP)               -- direccion: uc_a_collibra | collibra_a_uc; estado: ok, error, reintento, conflicto
```
Seed: business rows for cuentas_saldos (saldo_diario, movimiento_diario, saldo_prom_mensual) and tarjetas_consumos (consumo_diario, consumo_por_comercio), dominio `banca_personas`, responsable `equipo.cuentas` or `equipo.tarjetas`, steward `steward.banca_personas`, 6 glossary terms. Include one row with `aprobado=false` so the sync log shows a skipped attribute, and one classification that differs from the contract so a conflict is logged.

One writer per attribute: the Collibra sync writes `dominio`, responsable, steward and terminos (as tags or comments). `contratos aplicar` writes everything else. Classification overlap is logged as `conflicto`, never overwritten.

## 4. SQL file conventions (B and E)

- Placeholders, substituted by `contratos.sqlrunner`:
  - `{catalogo}` and `{catalogo_gob}`: the physical catalog from `BCP_CATALOGO`. Both are the same catalog.
  - `{esquema_gobierno}` = `bcp_gob_gobierno`; `{esquema_collibra}` = `bcp_gob_collibra_mock`.
  - `{core}`, `{cuentas_saldos}`, `{tarjetas_consumos}`, `{riesgo}`: each expands to `<catalogo fisico>.<prefijo_esquema><esquema>`, a two-part schema name. Write `{core}.movimiento_core`, never `{catalogo}.core.movimiento_core`.
  - `{ambiente}`.
  No other braces outside string literals.
- No catalog-creating DDL anywhere: the catalog already exists. Schemas use `CREATE SCHEMA IF NOT EXISTS {core}` (or `CREATE SCHEMA IF NOT EXISTS {catalogo_gob}.{esquema_gobierno}` for governance).
- Never write a catalog name, logical or physical, inside SQL.
- One statement per `;`. No `--` comment at the end of a line that also holds SQL.
- Idempotent: `CREATE ... IF NOT EXISTS`, `CREATE OR REPLACE` for views, `INSERT OVERWRITE` or `MERGE` for data.
- Transformations (`transformaciones/<producto>/<tabla>.sql`) only do `INSERT OVERWRITE {<esquema>}.<tabla> SELECT ...`, using the placeholder of the table's logical schema (for example `{cuentas_saldos}.saldo_diario`). They never create or alter tables (the contract does).
- Spark SQL dialect (works on serverless SQL warehouses and serverless compute).

## 5. Contract format (ODCS v3.1, validated with `vendor/odcs/odcs-json-schema-v3.1.0.json`, Draft 2019-09)

Top level is closed. BCP fields live only in `customProperties` lists of `{property, value}`:

| Level | Property | Value |
|---|---|---|
| contract | `bcp.grupo_lectura` | group name |
| contract | `bcp.slo_disponibilidad` | string percent, e.g. "99.5" |
| contract | `bcp.usos_permitidos` | list of strings |
| contract | `bcp.consumidores` | list of consumer areas |
| table (schema object) | `bcp.modulo` | string |
| table | `bcp.frecuencia` | one of `horaria`, `cada_4_horas`, `diaria`, `semanal`, `mensual` |
| table | `bcp.horario` | "HH:MM", required for diaria, semanal, mensual |
| table | `bcp.insumos` | list of `esquema.tabla` (catalog comes from the environment) |
| table | `bcp.referencias` | list of `esquema.tabla` reference or dimension tables: must exist (B02) but do not limit frequency (no B03) |
| table | `bcp.transformacion` | repo-relative SQL path |
| column (property) | `bcp.dato_personal` | true or false |
| column | `bcp.mascara` | `parcial` |

- Frequency in minutes: horaria 60, cada_4_horas 240, diaria 1440, semanal 10080, mensual 43200. Rule B03: a table's minutes must be greater than or equal to the minutes of every input. Input frequency comes from the input's contract (registry or repo) if it has one, else from the `bcp_frecuencia` tag of the source table.
- Classification order: publico < interno < confidencial < restringido. A personal column (by `bcp.dato_personal: true`, or a name matching `email|correo|dni|documento|telefono|celular|nombre_completo|nombre_titular|direccion`) must have classification confidencial or restringido, else B04. Personal columns get the mask on apply.
- `servers` entries: `catalog` is the **logical** catalog (`bcp_dev` for dev, `bcp_pre` for pre) and `schema` is the **logical** schema (`core`, `cuentas_saldos`, ...). The server whose `environment` equals the target environment is used (`local` uses `dev`).
  ```
  servers:
    - server: dev
      type: databricks
      environment: dev
      catalog: bcp_dev
      schema: cuentas_saldos
  ```
- Physical full name = `<catalogo fisico>.<prefijo_esquema><schema>.<physicalName>`. The physical catalog comes from `BCP_CATALOGO` and the prefix from the environment (`bcp_dev_` or `bcp_pre_`).
- Quality: `type: sql`, `query` with `${object}` (replaced by the full table name), `mustBe` (number). Optional `description` is shown in reports.
- Cron (Quartz, America/Lima): horaria `0 0 * * * ?`; cada_4_horas `0 0 0/4 * * ?`; diaria `0 MM HH * * ?`; semanal `0 MM HH ? * MON`; mensual `0 MM HH 1 * ?`.

## 6. Policies (`politicas/`, read from main by the control)

- `aprobacion.yaml`: levels as in the deck; highest triggered level wins. Exceptions in `excepciones.yaml` (`excepcion_id`, `contrato_id`, `regla_codigo`, `motivo`, `aprobado_por`, `aprobado_en`, `vence_en`) lift a matching block until `vence_en`.
- `obligatorios.yaml`: mandatory attribute paths (B01 when missing).
- `aprobadores.yaml`: GitHub users per role and level; `permitir_autoaprobacion`.

Triggers the engine must compute (names are the policy keys):
`cambio_aditivo`, `cambio_incompatible` (removed table or column, type change, required false to true, primary key change), `cambia.frecuencia`, `cambia.insumos`, `cambia.slo`, `cambia.clasificacion` (any existing column's classification changed), `cambia.grupo_lectura`, `cambia.mascara`, `publica_a_nuevos_consumidores` (new contract, or new values in `bcp.consumidores`), `posible_duplicado` (deterministic score >= `ia.umbral_duplicado` against another registered table), `dependientes_afectados` (count > 0), `cambia_politicas` (PR touches `politicas/`). Outside contracts (`motor.fuera_de_contrato`): a PR touching `politicas/`, `config/`, `src/`, `vendor/`, `scripts/`, `.github/`, `jobs/`, `resources/`, `sql/`, `notebooks/` or `databricks.yml` gets the level of `cambia_politicas`, never below NIVEL_2, even with no contract change; a changed `transformaciones/<producto>/` file without its contract adds that product (NIVEL_1, its owner approves; evidence `productos_extra`). The control copies `vendor/` and `config/` from main into `.base/` and passes `--config`. New tables or new columns are additive; their classification is new, not changed.

## 7. Engine (owned by A): package `src/contratos`

Modules (A may add private helpers):
`contexto` (Contexto: raiz, ambiente, names), `modelo` (dataclasses), `parser` (YAML to model, schema validation), `sqlutil` (ident, literal), `sqlrunner` (placeholder substitution, statement split, execute), `reglas/` (one module per rule), `politica` (level evaluation), `informe` (Markdown and JSON), `generador` (bundle YAML), `aplicar` (DDL and metadata, `--plan`), `registro` (registry and deployments), `evidencia` (writes evidence rows), `collibra` (completar and sync), `cobertura`, `ia` (ai_similarity duplicates, classification cross-check), `ejecucion` (job entry points), `cli` and `__main__`.

Adapters (`src/contratos/adaptadores/`), all behind small protocols so tests use fakes:
- `EjecutorSQL`: `ejecutar(sql, parametros=None) -> list[dict]`. Implementations: `SparkEjecutor(spark)`, `WarehouseEjecutor(workspace_client, warehouse_id)` (Statement Execution API, named parameters, polls with timeout), `FakeEjecutor` (in tests).
- `CatalogoUC`: table exists, columns, table tags, column tags (via information_schema through the ejecutor).
- `Linaje`: downstream of a table from `system.access.table_lineage`: rows with target table, or `entity_type = 'DASHBOARD_V3'`. Exclude targets in the governance catalog, the table itself and non-table, non-dashboard entities. Jobs are reported as `via` but not counted. If the system table is unreadable, return `None` and the rule says impact uses declared inputs only.
- `Grupos`: does an account group exist (SDK). Missing group is a warning, never a block.
- `Git`: read a file at a ref (`git show <ref>:<path>`), list changed files between refs.

### 7.1 CLI: `python -m contratos <comando>`

Global options: `--raiz PATH` (default cwd), `--ambiente local|dev|pre` (default dev), `--sin-databricks` (offline: no adapters, rules needing Databricks report `omitida`), `--politicas PATH` (default `politicas/`; CI passes main's copy), `--config PATH` (ruta a un ambientes.yaml alternativo (pruebas); optional, default `config/ambientes.yaml`).

| Command | Purpose | Exit |
|---|---|---|
| `importar --tabla esquema.tabla [...] --producto P --salida F [--tableinfo-json F]` | UC TableInfo to ODCS skeleton; optional raw TableInfo JSON for `datacontract import databricks --source` | 0 / 2 |
| `completar CONTRATO --desde collibra [--escribir]` | Fill domain, team, descriptions, classification from collibra_mock; list missing mandatory attributes | 0 / 2 |
| `validar --base-ref REF --head-ref REF [--contrato F ...] [--registrar-evidencia] [--pr N] [--sha S] [--repositorio R] [--salida-md F] [--salida-json F]` | The control. Default contracts = changed `contratos/*.odcs.yaml` between refs | 0 approvable, 1 blocked, 2 error |
| `generar --ambiente E [--salida resources/generados]` | Render bundle job YAML for every active contract | 0 / 2 |
| `aplicar --ambiente E [--plan --salida-json F]` | Create or alter product tables from contracts, comments, tags, grants, masks; `--plan` only computes | 0 / 2 |
| `anexar-plan --informe F --plan-bundle F [--plan-uc F]` | Append the deployment plan section to the PR report | 0 / 2 |
| `registrar --ambiente E --sha S [--pr N] [--run-ids ...]` | Close and open registry versions, contrato_activos, despliegues, excepciones mirror | 0 / 2 |
| `cobertura --ambiente E` | Write coverage rows | 0 / 2 |
| `collibra-sync --ambiente E --direccion uc_a_collibra|collibra_a_uc` | Mock two-way sync, writes sync_log | 0 / 2 |
| `sql --ambiente E --archivo F` | Run a SQL file with placeholders (used by setup jobs) | 0 / 2 |

Warehouse id comes from env `DATABRICKS_WAREHOUSE_ID`. The physical catalog comes from env `BCP_CATALOGO`; without it the command stops with a configuration error, except with `--sin-databricks`. Auth uses the SDK default chain (profile, OIDC or OAuth secret); the engine never reads tokens itself.

### 7.2 Rules and outputs

| regla_id | Checks | Failure code |
|---|---|---|
| ESQUEMA_ODCS | contract validates against the vendored schema | B01 |
| COMPLETITUD | mandatory attributes from `obligatorios.yaml` | B01 |
| COMPATIBILIDAD | diff against the base version: additive or incompatible; version bump expected (warning if not) | none (sets triggers) |
| INSUMOS | every `bcp.insumos` and `bcp.referencias` entry exists in UC (or is a table added in the same PR) | B02 |
| FRECUENCIA | B03 rule above | B03 |
| SEGURIDAD | every column classified; personal columns classified high enough; read group exists (warning) | B04 |
| IMPACTO | for tables whose definition CHANGED (not added, not unchanged): dependents from the registry and repo contracts (tables whose `bcp.insumos` or `bcp.referencias` include it) plus lineage | none (sets trigger) |
| DUPLICADOS | deterministic similarity (name 0.30, tokens 0.20, columns 0.35, types 0.15, +0.10 same domain) against registered tables of other contracts or other tables; gray zone gets `ai_similarity` evidence | none (sets `posible_duplicado`) |
| CLASIFICACION_IA | declared classification vs Data Classification `class.*` column tags | none (evidence only) |

AI never changes a verdict or a level: `DUPLICADOS` level effect comes only from the deterministic score; `ai_similarity` and `CLASIFICACION_IA` are `es_evidencia_ia = true`.

`evidencia.json`:
```
{"ejecucion_id": "...", "motor_version": "0.1.0", "politica_version": 3, "origen": "pr|local|despliegue",
 "repositorio": "...", "pr": 12, "sha": "...", "ambiente": "dev",
 "resultado_global": "APROBABLE|BLOQUEADO", "nivel_global": "NIVEL_2",
 "contratos": [{"contrato_id": "cuentas_saldos", "version_base": "1.3.0", "version_nueva": "1.4.0",
   "resultado": "APROBABLE", "nivel": "NIVEL_1", "disparadores": ["cambio_aditivo"],
   "reglas": [{"regla_id": "COMPLETITUD", "estado": "ok", "codigo": null, "mensaje": "18 de 18 atributos obligatorios", "detalle": {}, "es_evidencia_ia": false}],
   "dependientes": [{"nombre": "riesgo.exposicion_diaria", "tipo": "tabla|tablero", "via": "linaje|contrato", "por": "job 123"}]}]}
```

PR report Markdown (exact first line is the sticky marker; Spanish; no URLs to the workspace):
```
<!-- control-contratos -->
### Control de contratos · cuentas_saldos v1.3.0 → v1.4.0
**Resultado: NIVEL 1 · aprueba el responsable del producto**

| | Regla | Resultado |
|---|---|---|
| ✅ | Completitud | 18 de 18 atributos obligatorios |
| ⛔ | Frecuencia | B03 · saldo_diario pide cada 4 horas, pero su insumo movimiento_core se actualiza una vez al día |
...
**Impacto:** 3 activos dependientes: ...
**Evidencia IA (no decide):** ...
**Evidencia:** ejecución <id corto> · contrato v1.4.0 · commit <sha corto>
```
Icons: ✅ ok, ⚠️ advertencia, ⛔ falla, ➖ omitida. One section per changed contract when several change. `anexar-plan` appends `**Plan en dev:** crear 1 job, 1 tabla, 3 etiquetas, 1 permiso` style lines.

## 8. Generator output (A renders, C includes)

`resources/generados/<contrato_id>__<tabla>.job.yml`, one file per job (one job per table), keys sorted, deterministic, first line `# Generado desde contratos/<contrato_id>.odcs.yaml por contratos generar. No editar.` (the generator only deletes stale `.job.yml` files that carry this header). The same command writes `resources/generados/genie_contratos.yml` from `genie/espacio.yaml` (resource `genie_spaces.contratos_preguntas`). Shape of each job:
```
resources:
  jobs:
    <contrato_id>__<tabla>:
      name: "<contrato_id> · <tabla>"
      description: "Generado desde el contrato <contrato_id> v<version>. No editar."
      tags: {producto: <contrato_id>, modulo: <modulo>, contrato_version: "<version>", generado_por: contratos}
      performance_target: STANDARD
      schedule: {quartz_cron_expression: "<cron>", timezone_id: America/Lima}
      tasks:
        - task_key: cargar
          spark_python_task: {python_file: ../../jobs/ejecutar_tabla.py, parameters: ["--raiz", "${workspace.file_path}", "--ambiente", "${bundle.target}", "--contrato", "<contrato_id>", "--tabla", "<tabla>"]}
          environment_key: motor
        - task_key: validar_calidad
          depends_on: [{task_key: cargar}]
          spark_python_task: {python_file: ../../jobs/validar_calidad.py, parameters: [same]}
          environment_key: motor
        - task_key: certificar
          depends_on: [{task_key: validar_calidad}]
          spark_python_task: {python_file: ../../jobs/certificar.py, parameters: [same]}
          environment_key: motor
      environments:
        - environment_key: motor
          spec: {environment_version: "3", dependencies: ["pyyaml>=6", "jsonschema>=4.20"]}
```
Schedules are paused through bundle `presets.trigger_pause_status` (C), not in generated files.

## 9. Bundle (owned by C)

- `databricks.yml`: bundle name `contratos-datos-poc`; `include: [resources/base/*.yml, resources/generados/*.yml]`; variables `catalogo` (physical catalog, passed as `BUNDLE_VAR_catalogo`, no default), `prefijo_esquema` (set per target: `bcp_dev_` for local and dev, `bcp_pre_` for pre), `esquema_gobierno` (default `bcp_gob_gobierno`), `warehouse_id`, `carpeta_raiz` (workspace folder path, passed as `BUNDLE_VAR_carpeta_raiz`, never committed); `workspace.root_path: ${var.carpeta_raiz}/.bundle/${bundle.name}/${bundle.target}`.
- Targets `local` (default, presets name_prefix `[local] `), `dev` (`[dev] `), `pre` (`[pre] `); all with `presets.trigger_pause_status: PAUSED` and `presets.tags: {proyecto: contratos_datos_poc}`; no `mode: development`; no host or profile in the file (host from env `DATABRICKS_HOST` or `--profile` on the command line).
- `resources/base/`: `setup_datos.job.yml` (tasks `gobierno_01_esquemas` to `gobierno_04_collibra_semilla` and `core_01_esquemas` to `core_05_tabla_sin_contrato`, each runs `jobs/ejecutar_sql.py --archivo <sql file>`), `consumidor_riesgo.job.yml`, `collibra_sync.job.yml`, `cobertura.job.yml`, `tableros.yml` (dashboards `contratos_datos`: dataset_catalog `${var.catalogo}`, dataset_schema `${var.esquema_gobierno}`; `saldos_por_agencia`: dataset_catalog `${var.catalogo}`, dataset_schema `${var.prefijo_esquema}cuentas_saldos`; `file_path: ../../dashboards/<name>.lvdash.json`, `warehouse_id: ${var.warehouse_id}`, `parent_path: ${var.carpeta_raiz}/tableros`). Every task that runs a `jobs/*.py` file passes `"--catalogo", "${var.catalogo}"`.
- `jobs/*.py`: thin entry points; parse args (`--catalogo` sets `BCP_CATALOGO` before `Contexto` is built), build `Contexto`, `SparkEjecutor(spark)`, call `contratos.ejecucion.*` or `contratos.sqlrunner`. They add `<raiz>/src` to `sys.path`. With `--seco` the `Contexto` is built with `permitir_sin_entorno=True`.
- `notebooks/00_importar_contrato.py` (Databricks source format): `%pip install datacontract-cli[databricks]` pinned, fetch TableInfo with the SDK, write a temp JSON, run `datacontract import databricks --source <json>`, show the YAML, then run our `importar` for comparison. Spanish markdown cells.

## 10. CI/CD (owned by D), GitHub Actions on a public demo repo, GitHub Free

- Repository variable: `AUTH_MODO` (`oidc` or `secreto`). Secrets: `DATABRICKS_WAREHOUSE_ID`, `DATABRICKS_CLIENT_ID`, `NOMBRES_PROHIBIDOS`, `DATABRICKS_HOST`, `CARPETA_RAIZ`, `BCP_CATALOGO` (physical catalog; exported as `BCP_CATALOGO` and `BUNDLE_VAR_catalogo` in the jobs that run the engine or the bundle; masked in logs), `DATABRICKS_CLIENT_SECRET` (only when `AUTH_MODO=secreto`).
- OIDC mode: `permissions: id-token: write`, env `DATABRICKS_AUTH_TYPE=github-oidc`, `DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`. Secret mode: `DATABRICKS_CLIENT_ID` and `DATABRICKS_CLIENT_SECRET`.
- `control-contratos.yml` (pull_request to main): checkout with full history; copy main's `src/` and `politicas/` to `.base/`; run style linter and unit tests; run `.base` engine `validar` with `--politicas .base/politicas --registrar-evidencia`; if approvable: `generar --ambiente dev`, `databricks bundle validate --strict -t dev`, `databricks bundle plan -t dev -o json`, `aplicar --ambiente dev --plan`, `anexar-plan`; upsert the sticky comment; set label `nivel-1|nivel-2|nivel-3|bloqueado`; set commit status `aprobacion-nivel` to pending (or success when the level's roles are satisfied); exit 1 when blocked.
- `aprobacion-nivel.yml` (issue_comment created on PRs, and pull_request synchronize): parse `/aprobar <rol>` from users in main's `aprobadores.yaml`, bound to the current head SHA (approvals on older SHAs do not count); self-approval allowed only if `permitir_autoaprobacion`; post a reply and set the status.
- `desplegar.yml` (push to main, workflow_dispatch): find the merged PR for the commit; refuse unless its head SHA has `aprobacion-nivel=success`; deploy `dev` (generate, bundle deploy, aplicar, run the changed contracts' jobs, registrar).
- `promover.yml` (issue_comment `/promover-pre` on a merged PR by a `promocion_pre` approver, or workflow_dispatch): same steps for `pre`.
- `debug-oidc.yml` (workflow_dispatch): prints the OIDC token's `sub`, `aud` and `iss` claims only (never the token).
- `scripts/ci/` (stdlib only): `comentario.py` (upsert by marker), `estado.py` (commit status), `etiquetas.py`, `aprobaciones.py`, `plan_resumen.py` (parses `bundle plan -o json`: `{"plan_version":2,"plan":{"resources.jobs.x":{"action":"create|update|delete|recreate|skip"}}}`), `estilo.py` (fails on em dash, en dash, the tilde character used as approximation in Spanish text files, and on other customers' names, stored base64-encoded), `pr_de_commit.py`.
- Events created with GITHUB_TOKEN do not trigger other workflows; never rely on that.

## 11. Observability (owned by E)

- Views in `bcp_gob_gobierno` (`sql/vistas/`, CREATE OR REPLACE VIEW): `v_ejecuciones` (control_ejecuciones plus short ids), `v_resultados_reglas`, `v_registro_vigente`, `v_despliegues`, `v_calidad_ultima`, `v_sync_collibra`, `v_cobertura_ultima`, `v_resumen_producto` (one row per contrato_id and ambiente with version vigente, cambios 30 dias, bloqueados, nivel 2 y 3, calidad, ultima sincronizacion).
- Dashboard `dashboards/contratos_datos.lvdash.json` ("Contratos de datos"): bare table names over the views above (dataset_catalog `${var.catalogo}`, dataset_schema `${var.esquema_gobierno}`); filter by producto and ambiente; KPIs, recent changes table, rule results, deployments, Collibra sync, coverage; Genie linked via `uiSettings.genieSpace.overrideId: ${resources.genie_spaces.contratos_preguntas.id}`, resolved by the bundle at deploy time.
- Dashboard `dashboards/saldos_por_agencia.lvdash.json` ("Saldos por agencia"): reads `saldo_diario` only (dataset_catalog `${var.catalogo}`, dataset_schema `${var.prefijo_esquema}cuentas_saldos`); its queries create the lineage dependent. Its note mentions `core.agencias` for a later iteration: no query reads `core`, because a dataset cannot hard-code the environment prefix.
- `genie/espacio.yaml`: title "Contratos de datos · preguntas", `origen` with the markers `{catalogo}` and `{esquema_gobierno}`, the ten views with descriptions and per-column configs, one join spec, instructions with the canonical sections, 8 sample questions and 4 example SQL queries (fully qualified with the markers). `contratos generar` renders it to `resources/generados/genie_contratos.yml` (`src/contratos/genie.py`, tests in `tests/motor/test_genie.py`).

## 12. Scenarios (fixtures in `tests/escenarios/`, owned by main)

Each folder holds `base/contratos/` and `base/politicas/` (files as on main), `cambio/contratos/` (files on the PR head), `uc.json` (fake tables, tags, groups, detected classifications), `linaje.json` (fake `system.access.table_lineage` rows, including noise that must be excluded), `ia.json` (fake `ai_similarity` score) and `esperado.json`. `esperado.json` keys: `resultado`, `nivel`, `codigos` (exact sorted list of block codes), `dependientes` (exact count), `disparadores_incluye` (subset), `disparadores_excluye` (must be absent), `evidencia_ia` (bool). The engine's unit tests must run every folder offline with fakes and assert these keys. Exact similarity scores are not asserted.

| Folder | Change | Expected |
|---|---|---|
| `a_tabla_nueva` | add saldo_prom_mensual, v1.4.0 | APROBABLE, NIVEL_1, 0 dependents |
| `b1_frecuencia_bloqueada` | saldo_diario diaria to cada_4_horas on movimiento_core | BLOQUEADO, codes [B03] |
| `b2_insumo_intradia` | plus insumo movimiento_intradia | APROBABLE, NIVEL_2, 3 dependents (saldo_prom_mensual via contrato, riesgo.exposicion_diaria and Saldos por agencia via linaje) |
| `seguridad_email` | add email_titular classified only as interno | BLOQUEADO, codes [B04] |
| `duplicado_deterministico` | add saldos_cierre_cuenta, same columns as saldo_diario | APROBABLE, NIVEL_3 (posible_duplicado from the deterministic score) |
| `duplicado_zona_gris` | add posicion_cuentas_dia, different names, same meaning | APROBABLE, NIVEL_1, AI evidence present (fake ai_similarity 0.91), no posible_duplicado |
| `onboarding_tarjetas` | new contract tarjetas_consumos v1.0.0 | APROBABLE, NIVEL_3 (publica_a_nuevos_consumidores) |
