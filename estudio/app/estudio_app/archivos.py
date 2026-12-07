"""Archivos del Estudio en el Volume de Unity Catalog: plantillas, Excel subidos, versiones congeladas y salidas.

  plantillas/                         plantilla_contrato.xlsx y plantilla_contrato.yaml
  entradas/<borrador>/<archivo>.xlsx  lo que subio el productor
  versiones/<contrato>/<version>.yaml copia congelada de cada version enviada
  salidas/montecarlo/ y salidas/marketplace/  lo que genera la publicacion"""

import io


def ruta_version(contrato_id, version, borrador_id):
    return "versiones/" + contrato_id + "/" + version + "-" + borrador_id + ".yaml"


def ruta_entrada(borrador_id, nombre):
    seguro = "".join(ch for ch in str(nombre) if ch.isalnum() or ch in "._-") or "entrada.xlsx"
    return "entradas/" + borrador_id + "/" + seguro


class Archivos:
    def __init__(self, cliente, raiz_volumen):
        self.cliente = cliente
        self.raiz = raiz_volumen.rstrip("/")

    def _ruta(self, relativo):
        relativo = str(relativo).lstrip("/")
        if ".." in relativo.split("/"):
            raise ValueError("Ruta no permitida")
        return self.raiz + "/" + relativo

    def subir(self, relativo, datos):
        ruta = self._ruta(relativo)
        self.cliente.files.upload(ruta, io.BytesIO(datos), overwrite=True)
        return ruta

    def bajar(self, relativo):
        return self.cliente.files.download(self._ruta(relativo)).contents.read()

    def existe(self, relativo):
        try:
            self.cliente.files.get_metadata(self._ruta(relativo))
            return True
        except Exception:
            return False

    def listar(self, relativo):
        try:
            return [{"nombre": e.name, "ruta": e.path, "bytes": e.file_size, "carpeta": e.is_directory}
                    for e in self.cliente.files.list_directory_contents(self._ruta(relativo))]
        except Exception:
            return []


class ArchivosMemoria(Archivos):
    """Mismo contrato que Archivos, en memoria (pruebas)."""

    def __init__(self, raiz_volumen="/Volumes/c/e/v"):
        super().__init__(None, raiz_volumen)
        self.datos = {}

    def subir(self, relativo, datos):
        ruta = self._ruta(relativo)
        self.datos[ruta] = bytes(datos)
        return ruta

    def bajar(self, relativo):
        return self.datos[self._ruta(relativo)]

    def existe(self, relativo):
        return self._ruta(relativo) in self.datos

    def listar(self, relativo):
        prefijo = self._ruta(relativo).rstrip("/") + "/"
        return [{"nombre": r[len(prefijo):], "ruta": r, "bytes": len(v), "carpeta": False}
                for r, v in sorted(self.datos.items()) if r.startswith(prefijo)]
