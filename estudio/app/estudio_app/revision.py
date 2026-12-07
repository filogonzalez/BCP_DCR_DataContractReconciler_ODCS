"""Revision previa: corre el motor de contratos sobre un borrador y propone quien debe aprobar.

Las reglas son las mismas del motor (src/contratos), con las politicas del COE versionadas en politicas/.
La ruta de aprobacion sale del nivel que calcula la politica: el Estudio no decide nada por su cuenta."""

import pathlib
from dataclasses import dataclass, field

import yaml

ROL_HUB = "hub"
ROL_CUSTODIO = "custodio"
ETIQUETA_ROL = {ROL_HUB: "Hub de Productivización", ROL_CUSTODIO: "Custodio de datos"}
# Propuesta para validar con BCP: el Hub aprueba siempre; el custodio, cuando la politica marca nivel 3
# (contrato nuevo, clasificacion, grupos o mascaras, o nuevos consumidores).
RUTA_POR_NIVEL = {"NIVEL_1": [ROL_HUB], "NIVEL_2": [ROL_HUB], "NIVEL_3": [ROL_HUB, ROL_CUSTODIO]}
ICONO = {"ok": "✅", "advertencia": "⚠️", "falla": "⛔", "omitida": "➖"}


@dataclass
class Revision:
    valido: bool
    resultado: str
    nivel: str
    ruta: list
    codigos: list = field(default_factory=list)
    hallazgos: list = field(default_factory=list)
    disparadores: list = field(default_factory=list)
    dependientes: list = field(default_factory=list)
    diferencias: list = field(default_factory=list)
    error: str | None = None
    contrato_id: str | None = None
    version: str | None = None
    version_base: str | None = None

    @property
    def bloqueado(self):
        return not self.valido or self.resultado == "BLOQUEADO"

    def a_dict(self):
        return {"valido": self.valido, "resultado": self.resultado, "nivel": self.nivel, "ruta": list(self.ruta),
                "codigos": list(self.codigos), "hallazgos": list(self.hallazgos),
                "disparadores": list(self.disparadores), "dependientes": list(self.dependientes),
                "diferencias": list(self.diferencias), "error": self.error, "contrato_id": self.contrato_id,
                "version": self.version, "version_base": self.version_base}

    @classmethod
    def desde_dict(cls, d):
        d = dict(d or {})
        return cls(valido=d.get("valido", False), resultado=d.get("resultado", "BLOQUEADO"),
                   nivel=d.get("nivel", "BLOQUEADO"), ruta=d.get("ruta") or [], codigos=d.get("codigos") or [],
                   hallazgos=d.get("hallazgos") or [], disparadores=d.get("disparadores") or [],
                   dependientes=d.get("dependientes") or [], diferencias=d.get("diferencias") or [],
                   error=d.get("error"), contrato_id=d.get("contrato_id"), version=d.get("version"),
                   version_base=d.get("version_base"))


class Servicios:
    """Contexto del ambiente, politicas y adaptadores del motor. Se crean una vez por proceso."""

    def __init__(self, raiz, ambiente="dev", config=None, uc=None, linaje=None, grupos=None, ia=None,
                 permitir_sin_entorno=False):
        from contratos import politica
        from contratos.contexto import Contexto
        self.raiz = pathlib.Path(raiz)
        self.contexto = Contexto(self.raiz, ambiente, config=config, permitir_sin_entorno=permitir_sin_entorno)
        self.politicas = politica.cargar_politicas(self.raiz / "politicas")
        self.uc, self.linaje, self.grupos, self.ia = uc, linaje, grupos, ia

    @classmethod
    def reales(cls, raiz, ambiente, ejecutor, cliente):
        """Adaptadores contra Unity Catalog (SQL warehouse), linaje de tablas de sistema y grupos del workspace."""
        from contratos.adaptadores.catalogo import CatalogoUC
        from contratos.adaptadores.grupos import Grupos
        from contratos.adaptadores.ia import IA
        from contratos.adaptadores.linaje import Linaje
        s = cls(raiz, ambiente)
        s.uc = CatalogoUC(ejecutor)
        import inspect
        # El adaptador de linaje acepta el cliente (nombres de tableros) desde una version posterior del motor.
        acepta_cliente = "cliente" in inspect.signature(Linaje).parameters
        s.linaje = Linaje(ejecutor, cliente=cliente) if acepta_cliente else Linaje(ejecutor)
        s.grupos = Grupos(cliente)
        s.ia = IA(ejecutor) if s.contexto.duplicados_habilitado else None
        return s


def ruta_aprobacion(nivel):
    return list(RUTA_POR_NIVEL.get(nivel, []))


def _cargar(texto):
    datos = yaml.safe_load(texto) if texto else None
    return datos if isinstance(datos, dict) else None


def _props(lista):
    return {p.get("property"): p.get("value") for p in lista or [] if isinstance(p, dict)}


def _txt(valor):
    if isinstance(valor, list):
        return ", ".join(str(v) for v in valor) or "(vacio)"
    return "(vacio)" if valor in (None, "") else str(valor)


def diferencias(base, nuevo):
    """Lista legible de lo que cambia entre dos contratos (dicts ODCS). Sin base: contrato nuevo."""
    if not isinstance(nuevo, dict):
        return []
    if not isinstance(base, dict):
        tablas = [t.get("name") for t in nuevo.get("schema") or [] if isinstance(t, dict)]
        return ["Contrato nuevo con " + str(len(tablas)) + " tabla(s): " + ", ".join(str(t) for t in tablas)]
    salida = []
    if base.get("version") != nuevo.get("version"):
        salida.append("Version " + _txt(base.get("version")) + " a " + _txt(nuevo.get("version")))
    bt = {t.get("name"): t for t in base.get("schema") or [] if isinstance(t, dict)}
    nt = {t.get("name"): t for t in nuevo.get("schema") or [] if isinstance(t, dict)}
    for n in sorted(set(nt) - set(bt)):
        salida.append("Tabla nueva: " + str(n))
    for n in sorted(set(bt) - set(nt)):
        salida.append("Tabla quitada: " + str(n))
    for n in sorted(set(bt) & set(nt)):
        bp, np_ = _props(bt[n].get("customProperties")), _props(nt[n].get("customProperties"))
        for clave, etiqueta in (("bcp.frecuencia", "frecuencia"), ("bcp.insumos", "insumos"), ("bcp.horario", "horario"),
                                ("bcp.modulo", "modulo")):
            if bp.get(clave) != np_.get(clave):
                salida.append("En " + str(n) + ", cambia " + etiqueta + ": " + _txt(bp.get(clave)) + " a "
                              + _txt(np_.get(clave)))
        bc = {c.get("name"): c for c in bt[n].get("properties") or [] if isinstance(c, dict)}
        nc = {c.get("name"): c for c in nt[n].get("properties") or [] if isinstance(c, dict)}
        for c in sorted(set(nc) - set(bc)):
            salida.append("Columna nueva: " + str(n) + "." + str(c))
        for c in sorted(set(bc) - set(nc)):
            salida.append("Columna quitada: " + str(n) + "." + str(c))
        for c in sorted(set(bc) & set(nc)):
            for clave, etiqueta in (("physicalType", "tipo"), ("classification", "clasificacion"),
                                    ("required", "obligatoriedad")):
                if bc[c].get(clave) != nc[c].get(clave):
                    salida.append("En " + str(n) + "." + str(c) + ", cambia " + etiqueta + ": "
                                  + _txt(bc[c].get(clave)) + " a " + _txt(nc[c].get(clave)))
    bs = {(s.get("property"), s.get("element")): s.get("value") for s in base.get("slaProperties") or []
          if isinstance(s, dict)}
    ns = {(s.get("property"), s.get("element")): s.get("value") for s in nuevo.get("slaProperties") or []
          if isinstance(s, dict)}
    for clave in sorted(set(bs) | set(ns), key=lambda k: (str(k[0]), str(k[1]))):
        if bs.get(clave) != ns.get(clave):
            donde = clave[0] + (" de " + clave[1] if clave[1] else "")
            salida.append("Acuerdo de servicio " + donde + ": " + _txt(bs.get(clave)) + " a " + _txt(ns.get(clave)))
    bpc, npc = _props(base.get("customProperties")), _props(nuevo.get("customProperties"))
    for clave in sorted(set(bpc) | set(npc)):
        if bpc.get(clave) != npc.get(clave):
            salida.append("Atributo " + str(clave) + ": " + _txt(bpc.get(clave)) + " a " + _txt(npc.get(clave)))
    return salida


def revisar(servicios, texto, base_texto=None, otros_textos=()):
    """Revision previa de un borrador YAML. base_texto: version vigente (None si es nuevo).
    otros_textos: los demas contratos conocidos (registro), para insumos e impacto entre contratos."""
    from contratos import motor, parser
    from contratos.modelo import ErrorContrato
    from contratos.reglas import ContextoCambio
    try:
        contrato, errores = parser.cargar_texto(texto)
    except ErrorContrato as exc:
        return Revision(False, "BLOQUEADO", "BLOQUEADO", [], error=str(exc))
    base = None
    if base_texto:
        try:
            base = parser.cargar_texto(base_texto)[0]
        except ErrorContrato:
            base = None
    contratos = {}
    for t in otros_textos or ():
        try:
            c = parser.cargar_texto(t)[0]
        except ErrorContrato:
            continue
        if c.id:
            contratos[c.id] = c
    if contrato.id:
        contratos[contrato.id] = contrato
    sin_nombre = [str(i + 1) for i, t in enumerate(contrato.tablas) if not str(t.nombre or "").strip()
                  or str(t.nombre).strip().lower() == "none"]
    if not contrato.id or sin_nombre:
        falta = "el id del contrato" if not contrato.id else "el nombre de la tabla " + ", ".join(sin_nombre)
        return Revision(False, "BLOQUEADO", "BLOQUEADO", [], error="Complete " + falta + " antes de revisar",
                        contrato_id=contrato.id, version=contrato.version)
    ctx = ContextoCambio(contexto=servicios.contexto, contrato=contrato, base=base, contratos=contratos,
                         politicas=servicios.politicas, uc=servicios.uc, linaje=servicios.linaje,
                         grupos=servicios.grupos, ia=servicios.ia, archivos_cambiados=[], errores_esquema=errores)
    try:
        r = motor.evaluar_contrato(ctx)
    except Exception as exc:  # nombres no validos u otros datos que el motor no puede resolver
        return Revision(False, "BLOQUEADO", "BLOQUEADO", [], error="El contrato no se pudo revisar: " + str(exc),
                        contrato_id=contrato.id, version=contrato.version)
    return Revision(
        valido=True, resultado=r.resultado, nivel=r.nivel, ruta=ruta_aprobacion(r.nivel), codigos=list(r.codigos),
        hallazgos=[h.a_dict() for h in r.hallazgos], disparadores=list(r.disparadores),
        dependientes=list(r.dependientes), diferencias=diferencias(_cargar(base_texto), _cargar(texto)),
        contrato_id=r.contrato_id, version=r.version_nueva, version_base=r.version_base)


def resumen_texto(rev):
    """Una linea para la bandeja y los avisos."""
    if not rev.valido:
        return "El YAML no se pudo leer: " + str(rev.error)
    if rev.resultado == "BLOQUEADO":
        return "Bloqueado por " + ", ".join(rev.codigos) + ": corrija antes de enviar"
    roles = " y ".join(ETIQUETA_ROL.get(r, r) for r in rev.ruta)
    return "Listo para enviar. Aprueba: " + roles
