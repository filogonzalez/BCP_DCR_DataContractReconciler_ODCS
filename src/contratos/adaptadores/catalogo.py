"""CatalogoUC real: lee information_schema del catalogo a traves del ejecutor."""

from contratos import sqlutil


class CatalogoUC:
    def __init__(self, ejecutor):
        self._ejecutor = ejecutor

    @staticmethod
    def _partes(tabla_completa):
        catalogo, esquema, tabla = tabla_completa.split(".")
        return sqlutil.ident(catalogo), sqlutil.ident(esquema), sqlutil.ident(tabla)

    def _info(self, catalogo, vista):
        return sqlutil.ident(catalogo) + ".information_schema." + vista

    def tabla_existe(self, tabla_completa):
        cat, esq, tab = self._partes(tabla_completa)
        filas = self._ejecutor.ejecutar(
            "SELECT table_name FROM IDENTIFIER(:vista) WHERE table_schema = :esq AND table_name = :tab",
            {"vista": self._info(cat, "tables"), "esq": esq, "tab": tab})
        return len(filas) > 0

    def columnas(self, tabla_completa):
        cat, esq, tab = self._partes(tabla_completa)
        filas = self._ejecutor.ejecutar(
            "SELECT column_name, data_type FROM IDENTIFIER(:vista) WHERE table_schema = :esq AND table_name = :tab",
            {"vista": self._info(cat, "columns"), "esq": esq, "tab": tab})
        return {f["column_name"]: f["data_type"] for f in filas}

    def etiquetas_tabla(self, tabla_completa):
        cat, esq, tab = self._partes(tabla_completa)
        filas = self._ejecutor.ejecutar(
            "SELECT tag_name, tag_value FROM IDENTIFIER(:vista) WHERE schema_name = :esq AND table_name = :tab",
            {"vista": self._info(cat, "table_tags"), "esq": esq, "tab": tab})
        return {f["tag_name"]: f["tag_value"] for f in filas}

    def etiquetas_esquema(self, catalogo, esquema):
        filas = self._ejecutor.ejecutar(
            "SELECT tag_name, tag_value FROM IDENTIFIER(:vista) WHERE schema_name = :esq",
            {"vista": self._info(catalogo, "schema_tags"), "esq": sqlutil.ident(esquema)})
        return {f["tag_name"]: f["tag_value"] for f in filas}

    def etiquetas_columna(self, tabla_completa):
        cat, esq, tab = self._partes(tabla_completa)
        filas = self._ejecutor.ejecutar(
            "SELECT column_name, tag_name, tag_value FROM IDENTIFIER(:vista) "
            "WHERE schema_name = :esq AND table_name = :tab",
            {"vista": self._info(cat, "column_tags"), "esq": esq, "tab": tab})
        resultado = {}
        for f in filas:
            resultado.setdefault(f["column_name"], {})[f["tag_name"]] = f["tag_value"]
        return resultado

    def listar_tablas(self, catalogo, esquema):
        filas = self._ejecutor.ejecutar(
            "SELECT table_name FROM IDENTIFIER(:vista) WHERE table_schema = :esq ORDER BY table_name",
            {"vista": self._info(catalogo, "tables"), "esq": sqlutil.ident(esquema)})
        return [f["table_name"] for f in filas]
