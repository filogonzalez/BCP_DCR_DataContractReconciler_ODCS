# Contratos de datos · POC

Demostración del flujo de contratos de datos para BCP, con datos ficticios.

El contrato ODCS en Git es la única fuente. En cada pull request, el control valida el contrato y calcula el nivel de aprobación con las reglas del COE. Después genera la configuración de ejecución y la despliega en desarrollo y pre-producción. Unity Catalog recibe etiquetas, permisos, máscaras y certificación. Toda la evidencia queda en tablas de gobierno y en un tablero.

## Qué hay en el repositorio

| Carpeta | Contenido |
|---|---|
| `contratos/` | Contratos ODCS v3.1 con extensiones BCP |
| `politicas/` | Reglas de aprobación, atributos obligatorios, aprobadores y excepciones |
| `src/contratos/` | Motor del control y herramientas de línea de comandos |
| `transformaciones/` | SQL de carga de cada tabla del contrato |
| `resources/` | Bundle de Databricks: jobs base, tableros y jobs generados |
| `sql/` | Datos ficticios, tablas de gobierno, consumidores y vistas |
| `dashboards/` | Tableros AI/BI: contratos de datos y saldos por agencia |
| `genie/` | Espacio de Genie sobre las vistas de gobierno (se despliega con el bundle) |
| `.github/workflows/` | CI/CD: control, aprobaciones, despliegue y promoción |
| `docs/` | Interfaz técnica, guion de la demo, CI/CD y tableros |

## Comandos principales

```
python -m contratos validar --base-ref origin/main --head-ref HEAD
python -m contratos generar --ambiente dev
python -m contratos aplicar --ambiente dev --plan
databricks bundle plan -t dev
```

La guía paso a paso de los escenarios está en `docs/DEMO.md`.
