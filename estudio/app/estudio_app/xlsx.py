"""Lectura y escritura minima de .xlsx con la biblioteca estandar (zip + texto). Solo celdas de texto y numeros:
suficiente para la plantilla de contratos, sin openpyxl.

La lectura no usa un parser XML: un lector de etiquetas con expresiones regulares toma solo lo que la plantilla
necesita, rechaza declaraciones DOCTYPE y ENTITY y nunca expande entidades externas. Un Excel subido por un usuario
es entrada no confiable."""

import html
import io
import re
import zipfile

_REF = re.compile(r"([A-Z]+)(\d+)")
_ATRIB = re.compile(r'([\w:.-]+)\s*=\s*"([^"]*)"')
_SI = re.compile(r"<(?:\w+:)?si\b[^>]*>(.*?)</(?:\w+:)?si>", re.S)
_T = re.compile(r"<(?:\w+:)?t\b[^>]*>(.*?)</(?:\w+:)?t>|<(?:\w+:)?t\b[^>]*/>", re.S)
_SHEET = re.compile(r"<(?:\w+:)?sheet\b([^>]*)/?>", re.S)
_REL = re.compile(r"<(?:\w+:)?Relationship\b([^>]*)/?>", re.S)
_ROW = re.compile(r"<(?:\w+:)?row\b[^>]*>(.*?)</(?:\w+:)?row>|<(?:\w+:)?row\b[^>]*/>", re.S)
_CELDA = re.compile(r"<(?:\w+:)?c\b([^>]*?)(?:/>|>(.*?)</(?:\w+:)?c>)", re.S)
_V = re.compile(r"<(?:\w+:)?v\b[^>]*>(.*?)</(?:\w+:)?v>", re.S)
MAX_BYTES = 5 * 1024 * 1024
_TIPO_HOJA = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
_REL_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _esc(texto, atributo=False):
    return html.escape(str(texto), quote=atributo)


def _columna(letras):
    n = 0
    for ch in letras:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _letras(indice):
    texto = ""
    indice += 1
    while indice:
        indice, resto = divmod(indice - 1, 26)
        texto = chr(65 + resto) + texto
    return texto


def _hoja_xml(filas, anchos):
    cols = ""
    if anchos:
        cols = "<cols>" + "".join('<col min="%d" max="%d" width="%d" customWidth="1"/>' % (j + 1, j + 1, w)
                                  for j, w in enumerate(anchos)) + "</cols>"
    filas_xml = []
    for r, fila in enumerate(filas):
        celdas = []
        for c, valor in enumerate(fila):
            if valor is None or valor == "":
                continue
            ref = _letras(c) + str(r + 1)
            estilo = ' s="1"' if r == 0 else ""
            if isinstance(valor, (int, float)) and not isinstance(valor, bool):
                celdas.append('<c r="%s"%s><v>%s</v></c>' % (ref, estilo, valor))
            else:
                celdas.append('<c r="%s"%s t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>'
                              % (ref, estilo, _esc(valor)))
        filas_xml.append('<row r="%d">%s</row>' % (r + 1, "".join(celdas)))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            + cols + "<sheetData>" + "".join(filas_xml) + "</sheetData></worksheet>")


def escribir(hojas, anchos=None):
    """hojas: lista de (nombre, filas). La primera fila de cada hoja va en negrita. Devuelve los bytes del .xlsx."""
    anchos = anchos or {}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        overrides = "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="%s"/>' % (i + 1, _TIPO_HOJA)
                            for i in range(len(hojas)))
        z.writestr("[Content_Types].xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" '
                   'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" '
                   'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
                   + overrides + "</Types>")
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="' + _REL_DOC + '/officeDocument" Target="xl/workbook.xml"/>'
                   "</Relationships>")
        sheets = "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_esc(n, True), i + 1, i + 1)
                         for i, (n, _f) in enumerate(hojas))
        z.writestr("xl/workbook.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="' + _REL_DOC + '"><sheets>' + sheets + "</sheets></workbook>")
        rels = "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>'
                       % (i + 1, _REL_DOC, i + 1) for i in range(len(hojas)))
        rels += '<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/>' % (len(hojas) + 1, _REL_DOC)
        z.writestr("xl/_rels/workbook.xml.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   + rels + "</Relationships>")
        z.writestr("xl/styles.xml",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
                   '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
                   '<fills count="3"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill>'
                   '<fill><patternFill patternType="solid"><fgColor rgb="FFEEEDE9"/></patternFill></fill></fills>'
                   '<borders count="1"><border/></borders>'
                   '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
                   '<cellXfs count="2"><xf fontId="0" fillId="0" borderId="0"/>'
                   '<xf fontId="1" fillId="2" borderId="0" applyFont="1" applyFill="1"/></cellXfs>'
                   "</styleSheet>")
        for i, (nombre, filas) in enumerate(hojas):
            z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), _hoja_xml(filas, anchos.get(nombre)))
    return buf.getvalue()


def _parte(z, nombre):
    """Texto de una parte del zip; rechaza DTD y entidades (no hay expansion posible)."""
    info = z.getinfo(nombre)
    if info.file_size > MAX_BYTES:
        raise ValueError("El archivo es demasiado grande: " + nombre)
    texto = z.read(nombre).decode("utf-8", errors="replace")
    if "<!DOCTYPE" in texto or "<!ENTITY" in texto:
        raise ValueError("El archivo contiene declaraciones no permitidas (DOCTYPE o ENTITY)")
    return texto


def _atributos(texto):
    salida = {}
    for clave, valor in _ATRIB.findall(texto):
        salida[clave.split(":")[-1]] = html.unescape(valor)
    return salida


def _textos(fragmento):
    return "".join(html.unescape(m.group(1) or "") for m in _T.finditer(fragmento))


def _valor_celda(celda, compartidos):
    ac = _atributos(celda.group(1))
    cuerpo = celda.group(2) or ""
    tipo = ac.get("t")
    if tipo == "s":
        v = _V.search(cuerpo)
        idx = int(v.group(1)) if v and v.group(1).strip().isdigit() else -1
        return ac, (compartidos[idx] if 0 <= idx < len(compartidos) else "")
    if tipo == "inlineStr":
        return ac, _textos(cuerpo)
    v = _V.search(cuerpo)
    valor = html.unescape(v.group(1)) if v else ""
    if valor.endswith(".0") and valor[:-2].lstrip("-").isdigit():
        valor = valor[:-2]
    return ac, valor


def leer(datos):
    """Bytes de un .xlsx -> {nombre_hoja: [[texto, ...], ...]}. Las celdas vacias quedan como ''."""
    if len(datos) > MAX_BYTES:
        raise ValueError("El archivo supera los 5 MB")
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        nombres = set(z.namelist())
        compartidos = []
        if "xl/sharedStrings.xml" in nombres:
            compartidos = [_textos(m.group(1)) for m in _SI.finditer(_parte(z, "xl/sharedStrings.xml"))]
        destino = {}
        for m in _REL.finditer(_parte(z, "xl/_rels/workbook.xml.rels")):
            a = _atributos(m.group(1))
            destino[a.get("Id")] = a.get("Target", "")
        resultado = {}
        for m in _SHEET.finditer(_parte(z, "xl/workbook.xml")):
            a = _atributos(m.group(1))
            ruta = destino.get(a.get("id"), "").lstrip("/")
            if not ruta.startswith("xl/"):
                ruta = "xl/" + ruta
            if ruta not in nombres:
                continue
            filas = []
            for fila in _ROW.finditer(_parte(z, ruta)):
                valores = {}
                for celda in _CELDA.finditer(fila.group(1) or ""):
                    ac, valor = _valor_celda(celda, compartidos)
                    ref = _REF.match(ac.get("r", ""))
                    if ref:
                        valores[_columna(ref.group(1))] = str(valor).strip()
                filas.append([valores.get(i, "") for i in range(max(valores) + 1)] if valores else [])
            resultado[a.get("name")] = filas
        return resultado
