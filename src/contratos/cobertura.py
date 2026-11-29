"""cobertura: una fila por tabla de cada esquema del catalogo de producto, con o sin contrato vigente."""

from contratos.adaptadores.catalogo import CatalogoUC
from contratos.sqlrunner import Expr, insertar


def filas(contexto, tablas_por_esquema, cubiertas):
    """tablas_por_esquema: esquema logico -> [tabla]; cubiertas: nombre fisico completo -> contrato_id.

    Las filas guardan nombres logicos (catalogo bcp_dev, esquema core); el nombre fisico solo sirve para cruzar.
    """
    resultado = []
    for esquema in sorted(tablas_por_esquema):
        for tabla in sorted(tablas_por_esquema[esquema]):
            completo = contexto.tabla_fisica(esquema, tabla)
            contrato_id = cubiertas.get(completo)
            resultado.append({
                "ambiente": contexto.ambiente,
                "catalogo": contexto.catalogo_logico,
                "esquema": esquema,
                "tabla": tabla,
                "tiene_contrato": contrato_id is not None,
                "contrato_id": contrato_id,
                "evaluado_en": Expr("current_timestamp()"),
            })
    return resultado


def registrar(contexto, ejecutor):
    """Escribe la cobertura del ambiente en gobierno.cobertura (reemplaza las filas del ambiente)."""
    catalogo = CatalogoUC(ejecutor)
    tablas = {}
    for logico in sorted(contexto.esquemas):
        tablas[logico] = catalogo.listar_tablas(contexto.catalogo, contexto.esquema_fisico(logico))
    cubiertas = {}
    for fila in ejecutor.ejecutar(
            "SELECT nombre_completo, contrato_id FROM IDENTIFIER(:tabla) "
            "WHERE ambiente = :amb AND es_vigente = true",
            {"tabla": contexto.tabla_gobierno("contrato_activos"), "amb": contexto.ambiente}):
        cubiertas[fila["nombre_completo"]] = fila["contrato_id"]
    ejecutor.ejecutar("DELETE FROM IDENTIFIER(:tabla) WHERE ambiente = :amb",
                      {"tabla": contexto.tabla_gobierno("cobertura"), "amb": contexto.ambiente})
    filas_escritas = filas(contexto, tablas, cubiertas)
    for fila in filas_escritas:
        insertar(ejecutor, contexto.tabla_gobierno("cobertura"), fila, {})
    return filas_escritas
