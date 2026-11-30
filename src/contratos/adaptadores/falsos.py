"""Implementaciones falsas para pruebas y para el modo --sin-databricks. Todo sale de archivos o de datos en memoria."""

import json
import pathlib


class EjecutorFalso:
    """Registra sentencias y responde con filas predefinidas por fragmento de SQL."""

    def __init__(self, respuestas=None, fallar_en=None):
        self.sentencias = []
        self._respuestas = list((respuestas or {}).items())
        self._fallar_en = list(fallar_en or [])

    def ejecutar(self, sql, parametros=None):
        self.sentencias.append((sql, dict(parametros or {})))
        for fragmento in self._fallar_en:
            if fragmento in sql:
                from contratos.adaptadores.ejecutor import ErrorEjecucion
                raise ErrorEjecucion("Fallo simulado en: " + fragmento)
        for fragmento, filas in self._respuestas:
            if fragmento in sql:
                return [dict(f) for f in filas]
        return []


class CatalogoFalso:
    """Catalogo desde un diccionario con la forma de uc.json."""

    def __init__(self, tablas=None, columnas=None, clasificacion=None, esquemas=None):
        self._tablas = dict(tablas or {})          # nombre completo -> {"etiquetas": {...}}
        self._columnas = dict(columnas or {})      # nombre completo -> {columna: tipo}
        self._clasificacion = dict(clasificacion or {})  # catalogo.esq.tabla.col -> clase
        self._esquemas = dict(esquemas or {})      # catalogo.esquema -> {etiqueta: valor}

    def etiquetas_esquema(self, catalogo, esquema):
        return dict(self._esquemas.get(str(catalogo) + "." + str(esquema)) or {})

    def tabla_existe(self, tabla_completa):
        return tabla_completa in self._tablas

    def columnas(self, tabla_completa):
        return dict(self._columnas.get(tabla_completa, {}))

    def etiquetas_tabla(self, tabla_completa):
        return dict((self._tablas.get(tabla_completa) or {}).get("etiquetas") or {})

    def etiquetas_columna(self, tabla_completa):
        resultado = {}
        prefijo = tabla_completa + "."
        for ruta, clase in self._clasificacion.items():
            if ruta.startswith(prefijo) and "." not in ruta[len(prefijo):]:
                resultado.setdefault(ruta[len(prefijo):], {})[clase] = ""
        return resultado

    def listar_tablas(self, catalogo, esquema):
        prefijo = catalogo + "." + esquema + "."
        return sorted(t[len(prefijo):] for t in self._tablas if t.startswith(prefijo))

    @classmethod
    def desde_json(cls, datos):
        return cls(tablas=datos.get("tablas"), columnas=datos.get("columnas"),
                   clasificacion=datos.get("clasificacion_detectada"))


class GruposFalsos:
    def __init__(self, nombres):
        self._nombres = set(nombres)

    def existe(self, nombre):
        return nombre in self._nombres


class LinajeFalso:
    def __init__(self, filas):
        self._filas = list(filas)

    def filas(self, tabla_completa):
        return [dict(f) for f in self._filas if f.get("source_table_full_name") == tabla_completa]


class IAFalsa:
    def __init__(self, puntaje):
        self._puntaje = float(puntaje)

    def similitud(self, texto_a, texto_b):
        return self._puntaje


class GitCarpetas:
    """Git falso: cada ref es una carpeta (por ejemplo tests/escenarios/<caso>/base).

    La carpeta de un ref contiene contratos/ y, opcionalmente, politicas/.
    archivos_cambiados compara los archivos presentes en la carpeta de head (agregados o modificados).
    """

    def __init__(self, raices):
        self._raices = {ref: pathlib.Path(ruta) for ref, ruta in raices.items()}

    def _raiz(self, ref):
        if ref not in self._raices:
            raise KeyError("Ref desconocido en el git falso: " + str(ref))
        return self._raices[ref]

    def archivos_cambiados(self, base, head):
        raiz_head = self._raiz(head)
        raiz_base = self._raiz(base)
        cambiados = []
        for ruta in sorted(raiz_head.glob("contratos/*.odcs.yaml")) + sorted(raiz_head.glob("politicas/*.yaml")):
            rel = ruta.relative_to(raiz_head).as_posix()
            anterior = raiz_base / rel
            if not anterior.is_file() or anterior.read_bytes() != ruta.read_bytes():
                cambiados.append(rel)
        return cambiados

    def listar(self, ref, carpeta):
        return sorted(p.relative_to(self._raiz(ref)).as_posix()
                      for p in (self._raiz(ref) / carpeta).glob("*.odcs.yaml"))

    def leer(self, ref, ruta):
        archivo = self._raiz(ref) / ruta
        return archivo.read_text(encoding="utf-8") if archivo.is_file() else None


def cargar_fixture(carpeta):
    """Lee uc.json, linaje.json, ia.json de una carpeta de escenario si existen."""
    carpeta = pathlib.Path(carpeta)

    def leer(nombre):
        ruta = carpeta / nombre
        return json.loads(ruta.read_text(encoding="utf-8")) if ruta.is_file() else None

    uc = leer("uc.json")
    linaje = leer("linaje.json")
    ia = leer("ia.json")
    return {
        "catalogo": CatalogoFalso.desde_json(uc) if uc is not None else None,
        "grupos": GruposFalsos((uc or {}).get("grupos", [])) if uc is not None else None,
        "linaje": LinajeFalso(linaje) if linaje is not None else None,
        "ia": IAFalsa(ia["ai_similarity"]) if ia is not None and "ai_similarity" in ia else None,
    }

