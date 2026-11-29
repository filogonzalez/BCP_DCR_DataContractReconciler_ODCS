"""Ejecutores SQL: Spark (en el cluster) y SQL Warehouse por la API de Statement Execution."""

import logging
import time

LOG = logging.getLogger("contratos.ejecutor")


class ErrorEjecucion(RuntimeError):
    """La sentencia SQL fallo o no termino a tiempo."""


class SparkEjecutor:
    def __init__(self, spark):
        self._spark = spark

    def ejecutar(self, sql, parametros=None):
        df = self._spark.sql(sql, args=dict(parametros or {})) if parametros else self._spark.sql(sql)
        return [fila.asDict() for fila in df.collect()]


class WarehouseEjecutor:
    """Ejecuta con parametros nombrados y sondea hasta un tiempo maximo."""

    def __init__(self, cliente, warehouse_id, espera_s=50, pausa_s=1.0):
        self._cliente = cliente
        self._warehouse_id = warehouse_id
        self._espera_s = espera_s
        self._pausa_s = pausa_s

    def ejecutar(self, sql, parametros=None):
        from databricks.sdk.service.sql import StatementParameterListItem, StatementState

        params = [StatementParameterListItem(name=k, value=None if v is None else str(v), type="STRING")
                  for k, v in (parametros or {}).items()]
        respuesta = self._cliente.statement_execution.execute_statement(
            warehouse_id=self._warehouse_id,
            statement=sql,
            parameters=params or None,
            wait_timeout="30s",
        )
        limite = time.monotonic() + self._espera_s
        while True:
            estado = respuesta.status.state
            if estado == StatementState.SUCCEEDED:
                break
            if estado in (StatementState.FAILED, StatementState.CANCELED, StatementState.CLOSED):
                mensaje = respuesta.status.error.message if respuesta.status.error else str(estado)
                raise ErrorEjecucion("La sentencia fallo: " + str(mensaje))
            if time.monotonic() > limite:
                self._cliente.statement_execution.cancel_execution(respuesta.statement_id)
                raise ErrorEjecucion("La sentencia excedio el tiempo maximo de " + str(self._espera_s) + " s")
            time.sleep(self._pausa_s)
            respuesta = self._cliente.statement_execution.get_statement(respuesta.statement_id)
        if respuesta.result is None or respuesta.manifest is None:
            return []
        nombres = [c.name for c in respuesta.manifest.schema.columns]
        return [dict(zip(nombres, fila)) for fila in (respuesta.result.data_array or [])]
