"""Linaje real desde system.access.table_lineage. Devuelve None si la tabla del sistema no es legible.

La tabla del sistema solo trae el id de cada tablero. nombre_tablero lo resuelve con la API de tableros:
un tablero borrado o en la papelera deja de ser dependiente (None); si no se puede consultar, se usa el id.
"""

import logging

LOG = logging.getLogger("contratos.linaje")


class Linaje:
    def __init__(self, ejecutor, dias=30, cliente=None):
        self._ejecutor = ejecutor
        self._dias = int(dias)
        self._cliente = cliente
        self._tableros = {}

    def filas(self, tabla_completa):
        try:
            return self._ejecutor.ejecutar(
                "SELECT DISTINCT source_table_full_name, target_table_full_name, entity_type, entity_id "
                "FROM system.access.table_lineage "
                "WHERE source_table_full_name = :tabla AND event_date >= current_date() - INTERVAL "
                + str(self._dias) + " DAYS",
                {"tabla": tabla_completa})
        except Exception as exc:  # la tabla del sistema puede no ser legible para el principal
            LOG.warning("Linaje no disponible: %s", exc)
            return None

    def nombre_tablero(self, entity_id):
        """Nombre visible del tablero; None si fue borrado o esta en la papelera; el id si no se puede consultar."""
        clave = str(entity_id)
        if clave in self._tableros:
            return self._tableros[clave]
        nombre = clave
        if self._cliente is not None:
            try:
                tablero = self._cliente.lakeview.get(clave)
                estado = getattr(tablero.lifecycle_state, "value", tablero.lifecycle_state)
                nombre = None if estado == "TRASHED" else (tablero.display_name or clave)
            except Exception as exc:  # NotFound: borrado; otro error: se conserva el id
                if exc.__class__.__name__ in ("NotFound", "ResourceDoesNotExist"):
                    nombre = None
                else:
                    LOG.warning("No se pudo resolver el tablero %s: %s", clave, exc.__class__.__name__)
        self._tableros[clave] = nombre
        return nombre
