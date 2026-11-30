# CI/CD del control de contratos

Este documento describe cómo funciona el pipeline de GitHub Actions del proyecto, cómo se corresponde con el diseño de gobierno, cómo se traduce a Azure DevOps y qué protege GitHub en este repositorio público de demostración.

## 1. Piezas del pipeline

| Workflow | Disparador | Qué hace |
|---|---|---|
| `control-contratos.yml` | `pull_request` a `main` (opened, synchronize, reopened) | Linter, pruebas, motor `validar`, plan del bundle y del motor, comentario fijo, etiqueta de nivel y estado `aprobacion-nivel`. |
| `aprobacion-nivel.yml` | `issue_comment` con `/aprobar` y `pull_request` synchronize | Registra cada `/aprobar`, responde en el PR y recalcula el estado para el commit vigente. |
| `desplegar.yml` | `push` a `main` y `workflow_dispatch` | Resuelve el PR mergeado, aplica la guardia, despliega a `dev`, ejecuta los trabajos de los contratos cambiados y registra el despliegue. |
| `promover.yml` | `/promover-pre` en un PR mergeado y `workflow_dispatch` | Misma secuencia que `dev`, contra el target `pre`, solo para un aprobador de `promocion_pre`. |
| `debug-oidc.yml` | `workflow_dispatch` | Muestra solo los reclamos `sub`, `aud` e `iss` del token OIDC. Nunca muestra el token. |

Scripts de apoyo en `scripts/ci/` (biblioteca estándar de Python, sin dependencias externas):

- `comentario.py`: publica comentarios y mantiene el comentario fijo con el marcador `<!-- control-contratos -->`.
- `estado.py`: publica el estado `aprobacion-nivel` y aplica la guardia de despliegue.
- `etiquetas.py`: deja una sola etiqueta de nivel en el PR.
- `aprobaciones.py`: interpreta `/aprobar`, vincula cada aprobación al commit, calcula los requisitos por nivel y decide el resultado del control.
- `politica.py`: lee `politicas/aprobadores.yaml` (subconjunto de YAML, sin PyYAML).
- `pr_de_commit.py`: encuentra el PR mergeado de un commit o de un número de PR.
- `plan_resumen.py`: resume el plan de `databricks bundle plan -o json`.
- `jobs_cambiados.py`: lista los contratos cambiados y los trabajos generados de cada uno.
- `correr_jobs.py`: ejecuta los trabajos en un target y obtiene los ids de ejecución.
- `estilo.py`: linter de estilo (guiones, tilde de aproximación, nombres de otros clientes en base64).
- `debug_oidc.py`, `autenticar.sh`, `ejecutar.sh`: diagnóstico OIDC, autenticación y ejecución con enlaces ocultos.

## 2. Control del PR (`control-contratos.yml`)

1. El job toma el código del PR con historial completo y copia el motor, las políticas y los scripts de CI de `main` a `.base/`. Así un PR no puede cambiar las reglas con las que se le evalúa.
2. Corre el linter y las pruebas unitarias. Si fallan, el resultado es bloqueado.
3. Ejecuta `python -m contratos validar` con `.base/src` y `--politicas .base/politicas`. El código de salida es 0 (aprobable), 1 (bloqueado) o 2 (error).
4. Si es aprobable, genera el bundle de `dev`, valida el bundle con `--strict`, calcula el plan del bundle y el plan del motor, y anexa ambos planes al informe.
5. Escribe el comentario fijo, fija la etiqueta de nivel (`nivel-1`, `nivel-2`, `nivel-3` o `bloqueado`), publica el estado `aprobacion-nivel` y deja un resumen en el job.
6. El job termina en error cuando el resultado no es aprobable.

El comentario fijo incluye una línea oculta con el nivel, los productos y el commit. `aprobacion-nivel.yml` la usa para saber qué se exige. Solo un bot puede escribir esa línea, así que un comentario de una persona que la imite no cambia el nivel.

## 3. Niveles y aprobaciones

Los niveles y los roles salen de `politicas/aprobacion.yaml` y `politicas/aprobadores.yaml` en `main`. El motor calcula el nivel; el workflow solo lo traslada.

| Nivel | Roles que deben aprobar | Comando |
|---|---|---|
| NIVEL_1 | Responsable del producto, uno por cada producto cambiado | `/aprobar responsable_producto <producto>` |
| NIVEL_2 | COE | `/aprobar coe` |
| NIVEL_3 | COE y Gobierno de datos | `/aprobar coe` y `/aprobar gobierno` |
| BLOQUEADO | Nadie puede aprobar | Corregir el contrato y esperar el nuevo control |

Cambios fuera de los contratos:

- Un PR que cambia las reglas del control o la plataforma (`politicas/`, `config/`, `src/`, `vendor/`, `scripts/`, `.github/`, `jobs/`, `resources/`, `sql/`, `notebooks/` o `databricks.yml`) es al menos NIVEL_2 y lo aprueba el COE, aunque no toque ningún contrato. Se evalúa con las reglas de main, así que no puede rebajarse su propio nivel.
- Una transformación (`transformaciones/<producto>/`) cambiada sin cambio de su contrato exige al responsable de ese producto.
- Documentación, tableros, Genie y pruebas no suben el nivel.

Reglas de la aprobación:

- Un `/aprobar` cuenta solo para el commit que era la cabeza del PR cuando se escribió el comentario. Un push posterior invalida las aprobaciones anteriores.
- El usuario debe figurar en `aprobadores.yaml` para ese rol.
- La autoaprobación (el autor del PR aprueba su propio PR) solo se acepta si `permitir_autoaprobacion: true`. En ese caso la respuesta del bot indica que es modo demo.
- El estado `aprobacion-nivel` queda en `success` cuando se cubren los roles del nivel, en `pending` con los comandos que faltan, y en `failure` cuando el PR está bloqueado.

## 4. Despliegue a dev (`desplegar.yml`)

1. `pr_de_commit.py` busca el PR mergeado del commit (o usa el número indicado en `workflow_dispatch`). Sin PR mergeado no hay despliegue.
2. La guardia exige que el commit cabeza de ese PR tenga `aprobacion-nivel` en `success`. Si no, el despliegue se detiene y el PR recibe un aviso.
3. Con el código de `main`: genera el bundle, despliega con `databricks bundle deploy -t dev`, aplica tablas, etiquetas y permisos con `python -m contratos aplicar --ambiente dev`, y ejecuta cada trabajo `<contrato_id>__<tabla>` de los contratos cambiados.
4. Registra el despliegue y los ids de ejecución con `python -m contratos registrar`, y publica el resultado en el PR.

El job usa el environment `dev`. La regla de la rama `main` ya exige los checks antes del merge (sección 7); la guardia del paso 2 es una segunda barrera, en el momento del despliegue.

## 5. Promoción a pre (`promover.yml`)

- Se activa con un comentario `/promover-pre` en un PR mergeado, escrito por un usuario de `promocion_pre`, o con `workflow_dispatch` y el número del PR.
- El job `autorizar` comprueba que el PR esté mergeado, que quien pide la promoción esté autorizado y que pase la guardia.
- El job `promover` usa el environment `pre`, genera el bundle de `pre`, despliega con `-t pre` y sigue la misma secuencia que `dev` con `--ambiente pre`.

## 6. Mapeo a Azure DevOps

| Concepto en GitHub | Equivalente en Azure DevOps |
|---|---|
| `control-contratos.yml` en PR | Pipeline de validación con build validation en la política de la rama `main` |
| Estado `aprobacion-nivel` | Required template check o status check externo, marcado como requerido en la política de ramas |
| Guardia de despliegue | Check de aprobación y prueba de ramas (branch control) en el environment `dev` |
| Environment `dev` y `pre` | Environments con aprobaciones y checks (aprobadores por nivel, check de ramas y de horario) |
| Aprobaciones por `/aprobar` | Aprobaciones del PR en la política de ramas, con aprobadores por grupo de Azure AD |
| Promoción con `/promover-pre` | Aprobación manual en el environment `pre` |
| OIDC con subject de GitHub | Service connection con workload identity federation |

## 7. Protecciones de GitHub en el repositorio de demostración

El repositorio de la demo es público, y en un repositorio público GitHub Free incluye reglas de rama y aprobadores en los environments. La configuración es:

- Regla de la rama `main`: exige los checks `Control de contratos` (job de `control-contratos.yml`) y `aprobacion-nivel` (estado del commit), con la rama al día antes del merge. Así un PR bloqueado o sin las aprobaciones de su nivel no se puede mergear.
- Environment `pre`: exige la aprobación de un revisor antes de que corra el job `Promover a pre`. Es el equivalente de la aprobación manual del environment en Azure DevOps.
- Environment `dev`: sin revisores; la regla de rama y la guardia de despliegue bastan.

Lo que sigue siendo responsabilidad del diseño:

- Un PR puede modificar los workflows que se ejecutan para ese mismo PR. Por eso el control corre el motor, las políticas y los scripts de `main` (carpeta `.base/`).
- Cualquier persona puede comentar en un PR de un repositorio público. Un `/aprobar` o un `/promover-pre` solo cuenta si quien lo escribe figura en `politicas/aprobadores.yaml` de `main`.
- Los PR que vienen de un fork no reciben secretos, así que no despliegan ni escriben evidencia.
- Las personas con permiso de escritura pueden publicar estados de commit con la API. La guardia confía en el estado publicado por el workflow, así que la protección real también depende de quién tiene permiso de escritura.

En un repositorio privado, las reglas de rama y los aprobadores de environments requieren un plan de pago de GitHub. En Azure DevOps, las mismas protecciones son políticas de rama y checks del environment (sección 6).

## 8. Secretos y variables

Variables del repositorio (Settings, Secrets and variables, Actions, Variables):

| Nombre | Valor |
|---|---|
| `AUTH_MODO` | `oidc` o `secreto` |
| `RUNNER_DATABRICKS` | Etiqueta del runner propio para los jobs que llaman a Databricks. Vacía: `ubuntu-latest` (sección 13). |

Secretos del repositorio:

| Nombre | Cuándo |
|---|---|
| `DATABRICKS_HOST` | Siempre. URL del espacio de trabajo (se oculta en los logs). |
| `CARPETA_RAIZ` | Siempre. Carpeta del espacio de trabajo para el bundle (`BUNDLE_VAR_carpeta_raiz`). |
| `BCP_CATALOGO` | Siempre. Nombre del catálogo físico de Unity Catalog, el único que existe para dev y pre. Se exporta como `BCP_CATALOGO` y `BUNDLE_VAR_catalogo` en los jobs que ejecutan el motor o el bundle (`control-contratos`, `desplegar` y `promover`). Es un secreto de CI: GitHub lo oculta en los logs y el repositorio nunca lo contiene. |
| `DATABRICKS_CLIENT_ID` | Siempre. Id de la aplicación del service principal. No es una credencial, pero se guarda como secreto para que no aparezca en los logs de un repositorio público. |
| `DATABRICKS_WAREHOUSE_ID` | Siempre. Id del SQL warehouse que usan el motor y los tableros (`BUNDLE_VAR_warehouse_id`). Es un secreto por la misma razón que el id del service principal: los logs de un repositorio público son públicos. |
| `DATABRICKS_CLIENT_SECRET` | Solo con `AUTH_MODO=secreto`. |
| `NOMBRES_PROHIBIDOS` | Siempre. Lista separada por comas que usa el linter de estilo (sufijo `:propio` para nombres que también son palabras comunes). Vive solo como secreto, nunca en el repositorio. |

`GITHUB_TOKEN` lo provee GitHub en cada ejecución; no hace falta configurarlo.

Etiquetas (se crean solas al primer uso): `nivel-1`, `nivel-2`, `nivel-3`, `bloqueado`.

## 9. OIDC: sujetos a registrar en Databricks

La federación OIDC necesita el sujeto (`sub`) exacto de cada contexto de ejecución. Registre uno por contexto:

| Contexto | Sujeto en la forma clásica | Quién lo usa |
|---|---|---|
| Pull request | `repo:<dueño>/<repo>:pull_request` | `control-contratos.yml` (validación y bundle de dev) |
| Environment dev | `repo:<dueño>/<repo>:environment:dev` | `desplegar.yml` |
| Environment pre | `repo:<dueño>/<repo>:environment:pre` | `promover.yml` |
| Push a main sin environment | `repo:<dueño>/<repo>:ref:refs/heads/main` | Solo `debug-oidc` |

Los repositorios creados a partir del 15 de julio de 2026 pueden usar la forma `repo:<dueño>@<id-dueño>/<repo>@<id-repo>`. Para confirmar la forma exacta, ejecute `debug-oidc.yml` con `ambiente` igual a `dev` y `pre`, y copie el valor de `sub` del log. La audiencia (`aud`) también aparece ahí; si menciona el espacio de trabajo, se oculta, y debe tomarla de la configuración del federado en Databricks.

## 10. Operación

- Aprobar: comente `/aprobar coe`, `/aprobar gobierno` o `/aprobar responsable_producto <producto>` en el PR. El bot responde con el resultado.
- Ver el informe: comentario fijo del PR y resumen del job `control-contratos`.
- Promover: comente `/promover-pre` en el PR mergeado, o ejecute `promover` con el número del PR.
- Diagnosticar OIDC: ejecute `debug-oidc` con el environment que quiera verificar.

## 11. Supuestos que deben confirmarse

- El motor expone `python -m contratos` con los subcomandos de la sección 7.1 de INTERFAZ, y `src/contratos/` es un paquete con `__init__.py`.
- `databricks bundle run <job> -t <target> -o json` incluye el campo `run_id`. Si no lo incluye, `registrar` se ejecuta sin ids de ejecución.
- `databricks bundle deploy --auto-approve` existe en la versión de la CLI que usa `databricks/setup-cli@main`. Se recomienda fijar una versión concreta de la CLI.
- `databricks/setup-cli@main` está sin fijar. Para producción, fije la versión.
- PyYAML y jsonschema se instalan en cada job que usa el motor. Los scripts de `scripts/ci/` no los necesitan.

## 12. Pruebas locales

```
cd <raiz del repositorio>
/ruta/al/python -m unittest discover -s tests/ci -v
```

Las pruebas usan respuestas sintéticas y no hacen llamadas de red. Para que `discover -t .` encuentre el paquete `tests`, el repositorio necesita un `tests/__init__.py` vacío.

## 13. Runner propio cuando el espacio de trabajo filtra por IP

Si el espacio de trabajo de Databricks tiene una lista de acceso por IP, los runners de GitHub no llegan a la API (error 403 "blocked by Databricks IP ACL"). La lista de IP de GitHub cambia y tiene miles de rangos, así que no se agrega al espacio de trabajo. En su lugar:

- Los jobs que llaman a Databricks (`Control de contratos`, `Desplegar en dev`, `Promover a pre`) usan `runs-on: ${{ vars.RUNNER_DATABRICKS || 'ubuntu-latest' }}`. Con la variable vacía corren en GitHub; con una etiqueta, en un runner propio que sí está dentro de la red permitida.
- Los jobs que solo hablan con GitHub (aprobaciones, resolver el PR, autorizar la promoción) siguen en `ubuntu-latest`.
- En un runner propio no se instalan Python ni el CLI: el paso "Entorno del runner propio" agrega `PYTHON_CI_BIN` (archivo `.env` del runner) al `PATH` y comprueba que estén PyYAML, jsonschema, el SDK y el CLI.
- El mismo paso apunta `HOME` a la carpeta temporal del job, con una configuración de Databricks vacía y `DATABRICKS_AUTH_STORAGE=plaintext`: el CLI no lee los perfiles de la máquina y, como el servicio no tiene llavero del sistema, guarda el token en un archivo que se borra al terminar el job. Vive en el workflow y no en `autenticar.sh` porque el control usa los scripts de main.
- Un PR desde un fork nunca usa el runner propio, y en este repositorio público toda ejecución de un colaborador externo espera la aprobación del dueño.

En Azure DevOps la pieza equivalente es un agente propio (self-hosted agent) en una red permitida, o un pool de agentes administrados con red privada.

