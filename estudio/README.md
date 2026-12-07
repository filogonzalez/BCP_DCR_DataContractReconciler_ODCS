# Estudio de contratos (prueba de concepto)

Una Databricks App donde el productor escribe el contrato, el Estudio lo revisa con las mismas reglas del control,
el Hub de Productivización y el Custodio de datos lo aprueban, y el Estudio abre el pull request. El CI/CD de siempre
corre sin cambios. Después, el Estudio publica la ficha y vigila que el contrato se cumpla.

| Paso | Qué pasa | Dónde |
|---|---|---|
| 01 Escribir | Plantilla, Excel, tabla de Unity Catalog o asistente. Todo termina en un contrato ODCS | `app.py` (Escribir), `plantilla.py`, `metadatos.py`, `asistente.py` |
| 02 Revisar | El motor de `src/contratos` corre las reglas del COE y propone quién aprueba | `revision.py` |
| 03 Aprobar | Bandeja del Hub y del Custodio; un rechazo vuelve al productor con su comentario | `flujo.py`, Lakebase |
| 04 Entregar | El Estudio abre el PR en GitHub y luego lee el resultado del CI/CD | `entrega.py` |
| 05 Publicar | Cuando la versión ya está desplegada, un job guarda la ficha y genera las salidas para Monte Carlo y el Marketplace | `jobs/publicar.py`, `salidas.py` |
| 06 Vigilar | Un job revisa que cada tabla esté lista a la hora pactada y tan fresca como su frecuencia; una alerta SQL avisa al Hub | `jobs/vigilancia.py`, `vigilancia.py`, `resources/alerta.yml` |
| 07 Cambiar | Nueva versión desde la vigente, mismo camino | `app.py` (Escribir, Nueva versión) |

## Componentes

- **App:** Streamlit sobre Databricks Apps, con el motor de contratos copiado por `preparar.sh` en `app/motor/`.
- **Lakebase:** estado del flujo (borradores, decisiones, mensajes, eventos, solicitudes). El esquema `estudio` lo crea y es dueño el service principal de la app al arrancar (`app/lakebase/migrations/`).
- **Volume** `archivos_estudio`: Excel subidos, versiones congeladas, salidas para Monte Carlo y Marketplace.
- **Unity Catalog:**
  - la app solo lee: tablas, columnas, registro de contratos, linaje y activos de negocio;
  - las escrituras (fichas, cumplimiento) pasan por jobs.
- **Modelo fundacional:** endpoint de Model Serving o, en BCP, un modelo de Unity Gateway (`ESTUDIO_MODELO_SERVICIO`). Solo recibe metadatos, nunca filas de datos.
- **GitHub:**
  - el token vive en el secret scope `bcp-estudio`, clave `github_token`;
  - la app lo lee en tiempo de ejecución; nunca pasa por variables de entorno ni por el código.

## Desplegar

```bash
cd estudio
./preparar.sh                                 # copia el motor en app/motor
# Variables fuera del repositorio: .databricks/bundle/dev/variable-overrides.json con catalogo, warehouse_id,
# lakebase_rama, lakebase_base y correo_hub (o BUNDLE_VAR_*).
databricks bundle validate -p <perfil>
databricks bundle deploy -p <perfil>
databricks bundle run estudio -p <perfil>     # inicia la app
```

Después del primer despliegue:
1. Dar al service principal de la app `USE CATALOG` y `USE SCHEMA, SELECT` en los esquemas de los productos y de gobierno.
2. Cargar el token de GitHub con `databricks secrets put-secret bcp-estudio github_token`. Lo carga el dueño del repositorio.

## Pruebas

- Unitarias, sin red: `python -m unittest discover -s estudio/tests -t estudio/tests`.
  - La revisión previa coincide con el motor en los escenarios A, B1, B2 y onboarding.
  - Flujo de aprobación sobre SQLite, Excel de ida y vuelta, rechazo de archivos con DOCTYPE.
  - Asistente con reparación, entrega a GitHub, salidas y vigilancia de la hora pactada.
- De interfaz: el job `[estudio] Prueba de interfaz` dibuja cada página con `streamlit.testing` contra Unity Catalog real. Luego recorre enviar, aprobar como Hub y entregar.

## Límites de la demo

- **Roles:** una sola persona prueba los cuatro con "Ver como". En BCP cada rol es un grupo de Entra ID.
- **Identidad:** las lecturas y el asistente corren con el service principal de la app. En BCP se propone leer con los permisos de cada usuario.
- **Salidas:** las de Monte Carlo y del Marketplace son de referencia. Se ajustan a la librería de BCP y al API de su Marketplace privado.
- **Solicitud de acceso:** se registra y se aprueba en el Estudio; la demo no cambia grupos.
