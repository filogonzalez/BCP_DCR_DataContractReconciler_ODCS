# Guion de la demo

Datos ficticios con la marca BCP. Cada escenario es un pull request real.

## Antes de la sesión

1. El despliegue de `dev` y `pre` está al día y el job `setup_datos` terminó.
2. El job `consumidor_riesgo` corrió y el tablero "Saldos por agencia" se abrió al menos una vez. Así el linaje de `saldo_diario` ya muestra sus dependientes.
3. El tablero "Contratos de datos" y el espacio de Genie responden. El botón de Genie del tablero abre el espacio del mismo target (por ejemplo `[dev] Contratos de datos · preguntas`).
4. Pestañas abiertas: el repositorio en GitHub, Catalog Explorer en el catálogo lógico `bcp_dev` (el físico lo da la variable `BCP_CATALOGO`), los dos tableros y Genie.
5. La regla de la rama `main` exige los checks `Control de contratos` y `aprobacion-nivel`, y el environment `pre` pide la aprobación de un revisor (ver `docs/CICD.md`, sección 7).

## Orden de los escenarios

| Paso | Pull request | Qué se ve | Resultado esperado |
|---|---|---|---|
| 1 | `cuentas_saldos` v1.4.0 agrega `saldo_prom_mensual` | Comentario del control, etiqueta, plan de despliegue | NIVEL 1. Se aprueba con `/aprobar responsable_producto cuentas_saldos`, se fusiona y se despliega en dev; luego `/promover-pre` y se aprueba el despliegue del environment `pre` en Actions |
| 2a | `saldo_diario` pasa de diaria a cada 4 horas | El mismo comentario cambia a bloqueado | BLOQUEADO B03: la tabla pide más frecuencia que su insumo |
| 2b | Segundo commit del mismo PR: insumo `movimiento_intradia` | El comentario se actualiza con el impacto | NIVEL 2 con 3 dependientes. Se aprueba con `/aprobar coe` |
| 3 | `email_titular` clasificado como interno | Regla de seguridad | BLOQUEADO B04. GitHub no deja fusionar: falla el check requerido |
| 4 | `saldos_cierre_cuenta` igual a `saldo_diario` | Regla de duplicados | NIVEL 3 por posible duplicado. Sin las aprobaciones de COE y gobierno, GitHub no deja fusionar |
| 5 | `posicion_cuentas_dia`, otros nombres, mismo significado | Evidencia de IA marcada como "no decide" | NIVEL 1. La IA solo aporta evidencia |
| 6 | Segundo producto `tarjetas_consumos` v1.0.0 | Nuevos consumidores, máscara en `nombre_titular` | NIVEL 3. `/aprobar coe` y `/aprobar gobierno`, se fusiona y se despliega |

## Cómo crear cada rama

Los archivos de cada escenario salen de `tests/escenarios/<escenario>/cambio/contratos/`. Para el paso 1, por ejemplo:

```
git switch -c escenario-a main
cp tests/escenarios/a_tabla_nueva/cambio/contratos/cuentas_saldos.odcs.yaml contratos/
git commit -am "cuentas_saldos v1.4.0: agrega saldo_prom_mensual"
git push -u origin escenario-a
gh pr create --fill --base main
```

Los pasos 2 a 5 parten de main después del paso 1, porque su base es la versión 1.4.0.

## Qué decir en cada paso

- **Control:** cada regla explica qué revisó. El nivel no lo elige nadie: lo calcula la política del COE que vive en main.
- **Bloqueo:** el PR no avanza hasta corregir el contrato. La regla de la rama no deja fusionar, y el despliegue también se niega si falta la aprobación del nivel.
- **IA:** aporta evidencia y nunca cambia un nivel.
- **Despliegue:** el bundle se genera desde el contrato, se revisa el plan y luego se despliega. Unity Catalog recibe comentarios, etiquetas, permisos, máscaras y certificación.
- **Evidencia:** todo queda en las tablas de gobierno, en el tablero y en Genie. Preguntas que funcionan bien: "¿Por qué se bloqueó el último cambio de cuentas_saldos?", "¿Qué aprobaciones están pendientes?", "¿Qué tablas no tienen contrato?".

## Modo demo

En la demo una sola persona aprueba sus propios PR, por eso la política permite autoaprobación y el comentario lo marca como modo demo. Para BCP: `permitir_autoaprobacion: false` y aprobaciones nativas de Azure DevOps.
