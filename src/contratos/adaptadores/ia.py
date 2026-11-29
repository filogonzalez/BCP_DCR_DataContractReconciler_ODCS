"""IA real: ai_similarity a traves del ejecutor SQL. La IA es evidencia; nunca decide un nivel.

Si la funcion falla (region sin soporte, principal sin acceso, almacen sin la funcion), la IA se apaga para el
resto de la corrida y la regla informa "similitud n/d": el control sigue y el resultado no cambia.
"""

import logging

LOG = logging.getLogger(__name__)


class IA:
    def __init__(self, ejecutor):
        self._ejecutor = ejecutor
        self.disponible = True

    def similitud(self, texto_a, texto_b):
        if not self.disponible:
            return None
        try:
            filas = self._ejecutor.ejecutar(
                "SELECT ai_similarity(:a, :b) AS puntaje", {"a": texto_a, "b": texto_b})
        except Exception as exc:  # la IA es opcional: un fallo no detiene el control
            self.disponible = False
            LOG.warning("ai_similarity no disponible, la evidencia de IA queda omitida: %s", exc.__class__.__name__)
            return None
        if not filas or filas[0].get("puntaje") is None:
            return None
        return float(filas[0]["puntaje"])
