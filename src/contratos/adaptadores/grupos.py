"""Grupos reales por el SDK. Un grupo ausente se trata como advertencia, nunca como bloqueo."""

import logging

LOG = logging.getLogger(__name__)


class Grupos:
    def __init__(self, cliente):
        self._cliente = cliente

    def existe(self, nombre):
        """True o False; None si no se pudo consultar (el control sigue y lo informa como no verificado)."""
        try:
            return any(g.display_name == nombre for g in self._cliente.groups.list(attributes="displayName"))
        except Exception as exc:  # el principal puede no tener permiso para listar grupos
            LOG.warning("No se pudo consultar el grupo: %s", exc.__class__.__name__)
            return None
