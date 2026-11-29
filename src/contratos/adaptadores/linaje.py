"""Linaje real desde system.access.table_lineage. Devuelve None si la tabla del sistema no es legible."""

import logging

LOG = logging.getLogger("contratos.linaje")


class Linaje:
    def __init__(self, ejecutor, dias=30):
        self._ejecutor = ejecutor
        self._dias = int(dias)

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
