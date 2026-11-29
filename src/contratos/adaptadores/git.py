"""Git real (solo lectura): git show, git ls-tree y git diff. El motor nunca cambia el estado del repo."""

import pathlib
import subprocess


class GitCLI:
    def __init__(self, raiz):
        self._raiz = str(pathlib.Path(raiz))

    def _correr(self, *args):
        return subprocess.run(["git", "-C", self._raiz] + list(args), capture_output=True, text=True,
                              check=True).stdout

    def archivos_cambiados(self, base, head):
        salida = self._correr("diff", "--name-only", base + "..." + head)
        return sorted(linea for linea in salida.splitlines() if linea)

    def listar(self, ref, carpeta):
        salida = self._correr("ls-tree", "-r", "--name-only", ref, carpeta)
        return sorted(linea for linea in salida.splitlines() if linea.endswith(".odcs.yaml"))

    def leer(self, ref, ruta):
        try:
            return self._correr("show", ref + ":" + ruta)
        except subprocess.CalledProcessError:
            return None
