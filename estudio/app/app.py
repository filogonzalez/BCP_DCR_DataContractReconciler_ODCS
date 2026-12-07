"""Estudio de contratos (Databricks App, Streamlit). Esta capa solo dibuja; la logica vive en estudio_app/.

Recorrido: 01 Escribir, 02 Revisar, 03 Aprobar, 04 Entregar, 05 Publicar, 06 Vigilar, 07 Cambiar."""

import html
import json
import logging
import pathlib
import sys
import uuid

import streamlit as st
import yaml

RAIZ = pathlib.Path(__file__).resolve().parent
for _ruta in (str(RAIZ), str(RAIZ / "motor" / "src")):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

from estudio_app import almacen as alm  # noqa: E402
from estudio_app import archivos as arch  # noqa: E402
from estudio_app import asistente, config, entrega, flujo, metadatos, plantilla, revision, salidas, vigilancia  # noqa: E402

LOG = logging.getLogger("estudio")
st.set_page_config(page_title="Estudio de contratos", page_icon="📄", layout="wide")

PERSONAS = {
    "productor": ("Productor", "equipo.cuentas"),
    "hub": ("Hub de Productivización", "hub.productivizacion"),
    "custodio": ("Custodio de datos", "custodio.banca_personas"),
    "consumidor": ("Consumidor", "analista.riesgo"),
}
COLOR_ESTADO = {
    "borrador": ("#5A6F77", "#EEEDE9"), "en_revision": ("#8A5A00", "#FFF1D6"), "rechazado": ("#BD2B26", "#FFE3DE"),
    "aprobado": ("#00754E", "#DDF4EA"), "en_pr": ("#1B5FA8", "#E3EEF8"), "integrado": ("#1B5FA8", "#E3EEF8"),
    "desplegado": ("#00754E", "#DDF4EA"), "publicado": ("#0B2026", "#C4CCD6"),
    "cumple": ("#00754E", "#DDF4EA"), "incumple": ("#BD2B26", "#FFE3DE"), "pendiente": ("#8A5A00", "#FFF1D6"),
    "BLOQUEADO": ("#FFFFFF", "#0B2026"), "APROBABLE": ("#00754E", "#DDF4EA"),
}
ETIQUETA_EXTRA = {"cumple": "Cumple", "incumple": "Incumple", "pendiente": "Pendiente", "BLOQUEADO": "Bloqueado",
                  "APROBABLE": "Listo para enviar"}

st.markdown("""<style>
.chip{display:inline-block;padding:2px 10px;border-radius:12px;font-size:0.82rem;font-weight:600;margin-right:6px}
.tarjeta{border:1px solid #DCE0E2;border-radius:10px;padding:16px 18px;background:#FFFFFF;margin-bottom:12px}
.tarjeta h4{margin:0 0 6px 0;color:#1B3139}
.nota{color:#5A6F77;font-size:0.85rem}
.paso{display:inline-block;background:#F9F7F4;border:1px solid #DCE0E2;border-radius:8px;padding:4px 10px;margin:0 6px 6px 0;
font-size:0.85rem}
.paso b{color:#FF3621}
</style>""", unsafe_allow_html=True)


# ------------------------------------------------------------------ recursos (una vez por proceso)
@st.cache_resource(show_spinner=False)
def _cliente():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient()


@st.cache_resource(show_spinner="Conectando con Unity Catalog...")
def _servicios():
    from contratos.adaptadores.ejecutor import WarehouseEjecutor
    config.asegurar_entorno_motor()
    ejecutor = WarehouseEjecutor(_cliente(), config.warehouse_id())
    s = revision.Servicios.reales(config.raiz_motor(), config.ambiente(), ejecutor, _cliente())
    s.ejecutor = ejecutor
    s.metadatos = metadatos.Metadatos(ejecutor, s.contexto)
    return s


@st.cache_resource(show_spinner="Conectando con Lakebase...")
def _almacen():
    if config.almacen_local():
        return alm.almacen_local()
    from lakebase.migrations import aplicar
    engine = alm.engine_lakebase(_cliente())
    aplicar.aplicar(engine)
    return alm.Almacen(engine)


@st.cache_resource(show_spinner=False)
def _archivos():
    return arch.Archivos(_cliente(), config.volumen_ruta())


@st.cache_resource(show_spinner=False)
def _modelo():
    return asistente.cliente_modelo(_cliente(), servicio=config.modelo_servicio(), endpoint=config.modelo_endpoint())


# ------------------------------------------------------------------ utilidades de interfaz
def chip(estado):
    color, fondo = COLOR_ESTADO.get(estado, ("#1B3139", "#EEEDE9"))
    etiqueta = flujo.ETIQUETA_ESTADO.get(estado) or ETIQUETA_EXTRA.get(estado) or str(estado)
    return '<span class="chip" style="color:%s;background:%s">%s</span>' % (color, fondo, html.escape(etiqueta))


def rol_actual():
    clave = st.session_state.get("rol", "productor")
    etiqueta, nombre = PERSONAS[clave]
    return clave, etiqueta, nombre


def usuario_real():
    try:
        return st.context.headers.get("X-Forwarded-Email") or "local"
    except Exception:
        return "local"


def error(texto, exc=None):
    if exc is not None:
        LOG.exception(texto)
    st.error(texto + (": " + str(exc)[:300] if exc is not None else ""))


@st.cache_data(ttl=60, show_spinner=False)
def vigentes():
    try:
        return _servicios().metadatos.contratos_vigentes()
    except Exception:
        LOG.exception("No se pudo leer el registro de contratos")
        return []


def base_de(contrato_id):
    return next((v["yaml"] for v in vigentes() if v["contrato_id"] == contrato_id), None)


def version_vigente(contrato_id):
    return next((v["version"] for v in vigentes() if v["contrato_id"] == contrato_id), None)


def validar_esquema(texto):
    from contratos import parser
    from contratos.modelo import ErrorContrato
    try:
        return parser.cargar_texto(texto)[1]
    except ErrorContrato as exc:
        return [str(exc)]


def revisar_texto(texto, contrato_id=None):
    try:
        cid = contrato_id or (yaml.safe_load(texto) or {}).get("id")
    except yaml.YAMLError:
        cid = contrato_id
    otros = [v["yaml"] for v in vigentes() if v["contrato_id"] != cid]
    return revision.revisar(_servicios(), texto, base_de(cid), otros)


def crear_borrador(texto, origen, version_base=None):
    datos = yaml.safe_load(texto) or {}
    bid = _almacen().crear_borrador(str(datos.get("id") or "sin_id"), str(datos.get("version") or "0.1.0"), origen,
                                    texto, rol_actual()[2], titulo=datos.get("name"), version_base=version_base)
    _almacen().evento(bid, "creado", {"origen": origen}, rol_actual()[2], usuario_real())
    st.session_state["borrador_sel"] = bid
    return bid


def ir_al_editor():
    st.switch_page(PAGINAS["editor"])


def estado_run(run_id):
    run = _cliente().jobs.get_run(run_id)
    vida = run.state.life_cycle_state.value if run.state and run.state.life_cycle_state else "PENDING"
    resultado = run.state.result_state.value if run.state and run.state.result_state else None
    return vida, resultado


def nota_fuente(texto):
    st.markdown('<div class="nota">' + html.escape(texto) + "</div>", unsafe_allow_html=True)


# ------------------------------------------------------------------ barra lateral
with st.sidebar:
    st.markdown("### Estudio de contratos")
    st.radio("Ver como", list(PERSONAS), key="rol", format_func=lambda k: PERSONAS[k][0])
    st.caption("Modo demo: una sola persona prueba los cuatro roles. En BCP cada rol es un grupo de Entra ID.")
    with st.expander("Identidad y permisos"):
        st.write("Sesion con SSO: " + usuario_real())
        st.caption("Las lecturas de Unity Catalog y el asistente corren con el service principal de la app. "
                   "En BCP se propone leer con los permisos de cada usuario.")


# ------------------------------------------------------------------ paginas
def pagina_inicio():
    st.title("Estudio de contratos")
    st.markdown("El contrato se escribe y se aprueba antes. Se cumple y se vigila despues. **Su CI/CD queda igual.**")
    pasos = ["Escribir", "Revisar", "Aprobar", "Entregar", "Publicar", "Vigilar", "Cambiar"]
    st.markdown("".join('<span class="paso"><b>%02d</b> %s</span>' % (i + 1, p) for i, p in enumerate(pasos)),
                unsafe_allow_html=True)
    try:
        borradores = _almacen().listar()
    except Exception as exc:
        error("No se pudo leer el estado del Estudio en Lakebase", exc)
        return
    cuenta = {}
    for b in borradores:
        cuenta[b["estado"]] = cuenta.get(b["estado"], 0) + 1
    c = st.columns(5)
    c[0].metric("Borradores", cuenta.get("borrador", 0) + cuenta.get("rechazado", 0))
    c[1].metric("En revision", cuenta.get("en_revision", 0))
    c[2].metric("Aprobados sin PR", cuenta.get("aprobado", 0))
    c[3].metric("En PR o integrados", cuenta.get("en_pr", 0) + cuenta.get("integrado", 0))
    c[4].metric("Desplegados o publicados", cuenta.get("desplegado", 0) + cuenta.get("publicado", 0))
    nota_fuente("Fuente: estado del Estudio en Lakebase, al momento de abrir la pagina.")
    st.subheader("Borradores y versiones")
    if not borradores:
        st.info("Todavia no hay borradores. Empiece en Escribir: plantilla, Excel, tabla de Unity Catalog o asistente.")
    else:
        filas = ["<tr><th>Contrato</th><th>Version</th><th>Origen</th><th>Estado</th><th>Nivel</th><th>Actualizado</th></tr>"]
        for b in borradores[:40]:
            filas.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                html.escape(b["contrato_id"]), html.escape(b["version"]), html.escape(b["origen"]), chip(b["estado"]),
                html.escape(str(b.get("nivel") or "")), html.escape(str(b["actualizado_en"])[:16])))
        st.markdown('<table style="width:100%">' + "".join(filas) + "</table>", unsafe_allow_html=True)
    st.subheader("Contratos vigentes en " + config.ambiente())
    vig = vigentes()
    if vig:
        st.dataframe([{"contrato": v["contrato_id"], "version": v["version"], "dominio": v.get("dominio"),
                       "responsable": v.get("responsable"), "vigente desde": str(v.get("vigente_desde"))[:16],
                       "PR": v.get("pr_numero")} for v in vig], hide_index=True, use_container_width=True)
        nota_fuente("Fuente: registro de contratos en Unity Catalog, lo escribe el despliegue de su CI/CD.")
    else:
        st.info("No hay contratos vigentes registrados en este ambiente.")


def _tab_plantilla():
    st.markdown("Descargue la plantilla, completela en Excel y subala. El Estudio la convierte al estandar ODCS.")
    c1, c2 = st.columns(2)
    c1.download_button("Descargar plantilla Excel", plantilla.plantilla_excel(), "plantilla_contrato.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    c2.download_button("Descargar plantilla YAML", plantilla.plantilla_yaml(), "plantilla_contrato.yaml", "text/yaml")
    archivo = st.file_uploader("Subir Excel completo", type=["xlsx"])
    if archivo is not None:
        datos = archivo.getvalue()
        try:
            contrato, avisos = plantilla.desde_excel(datos)
        except Exception as exc:
            error("El Excel no se pudo leer con la plantilla", exc)
            return
        for a in avisos:
            st.warning(a)
        texto = plantilla.a_yaml(contrato)
        st.code(texto, language="yaml")
        if st.button("Crear borrador desde el Excel", type="primary"):
            bid = crear_borrador(texto, "excel")
            try:
                ruta = _archivos().subir(arch.ruta_entrada(bid, archivo.name), datos)
                _almacen().actualizar(bid, archivo=ruta)
            except Exception:
                LOG.exception("No se pudo guardar el Excel en el Volume")
            ir_al_editor()


def _tab_tabla():
    s = _servicios()
    esquemas = [e for e in s.metadatos.esquemas_logicos() if e != "core"] + ["core"]
    esquema = st.selectbox("Esquema de Unity Catalog (nombre logico)", esquemas)
    try:
        tablas = s.metadatos.tablas(esquema)
    except Exception as exc:
        error("No se pudieron listar las tablas", exc)
        return
    elegidas = st.multiselect("Tablas del producto", [t["tabla"] for t in tablas])
    producto = st.text_input("Identificador del producto", value=esquema)
    if st.button("Crear esqueleto desde Unity Catalog", type="primary", disabled=not elegidas):
        with st.spinner("Leyendo columnas, tipos y comentarios; completando con lo de negocio de Collibra..."):
            info = [{"tabla": t, "comentario": next((x["comentario"] for x in tablas if x["tabla"] == t), ""),
                     "columnas": s.metadatos.columnas(esquema, t)} for t in elegidas]
            try:
                activos = s.metadatos.activos_negocio(producto)
            except Exception:
                activos = []
            contrato, faltantes = metadatos.esqueleto(producto, esquema, info, activos)
        if faltantes:
            st.warning("Falta completar: " + ", ".join(faltantes))
        crear_borrador(plantilla.a_yaml(contrato), "tabla")
        ir_al_editor()


def _tab_asistente():
    s = _servicios()
    sesion = st.session_state.setdefault("sesion_chat", uuid.uuid4().hex[:10])
    st.markdown("Describa el producto. El asistente propone el contrato con los metadatos reales de Unity Catalog y "
                "las politicas del COE. **El asistente redacta y explica; las reglas deciden y las personas aprueban.**")
    nota_fuente("Modelo fundacional via " + ("Unity Gateway" if config.modelo_servicio() else "Model Serving")
                + ". Solo recibe metadatos (nombres, tipos, comentarios), nunca filas de datos.")
    with st.expander("Tablas que el asistente puede usar", expanded=True):
        esquema = st.selectbox("Esquema", s.metadatos.esquemas_logicos(), key="as_esquema")
        try:
            opciones = [t["tabla"] for t in s.metadatos.tablas(esquema)]
        except Exception:
            opciones = []
        elegidas = st.multiselect("Tablas", opciones, key="as_tablas")
        partir = st.checkbox("Partir del borrador seleccionado", value=False)
    try:
        historial = _almacen().mensajes(sesion)
    except Exception as exc:
        error("No se pudo leer la conversacion", exc)
        historial = []
    for m in historial:
        with st.chat_message("user" if m["rol"] == "usuario" else "assistant"):
            st.markdown(m["contenido"])
    pedido = st.chat_input("Ej.: contrato para saldos diarios por cuenta, listo antes de las 09:00, para riesgo")
    if pedido:
        with st.chat_message("user"):
            st.markdown(pedido)
        info = []
        for t in elegidas:
            try:
                info.append({"esquema": esquema, "tabla": t, "comentario": "", "columnas": s.metadatos.columnas(esquema, t)})
            except Exception:
                LOG.exception("No se pudieron leer columnas")
        borrador = None
        if partir and st.session_state.get("borrador_sel"):
            b = _almacen().obtener(st.session_state["borrador_sel"])
            borrador = b["yaml"] if b else None
        ejemplo = next((v["yaml"] for v in vigentes()), plantilla.plantilla_yaml())
        politicas = (config.raiz_motor() / "politicas" / "obligatorios.yaml").read_text(encoding="utf-8")
        existentes = "\n".join(v["contrato_id"] + ": " + str(v.get("nombre") or "") for v in vigentes())
        contexto = asistente.mensaje_contexto(politicas, plantilla.plantilla_yaml(), ejemplo,
                                              asistente.metadatos_texto(info), existentes, borrador)
        hist = [{"rol": m["rol"], "contenido": m["contenido"]} for m in historial[-8:]]
        with st.chat_message("assistant"):
            with st.spinner("El asistente esta redactando y validando el contrato..."):
                try:
                    r = asistente.conversar(_modelo(), hist, pedido, contexto, validar=validar_esquema)
                except Exception as exc:
                    error("El asistente no respondio", exc)
                    return
            st.markdown(r["respuesta"] or "Propuesta lista.")
            st.caption("Generado por IA: revise el contrato antes de enviarlo. La revision previa corre las reglas del COE.")
        _almacen().mensaje(sesion, "usuario", pedido)
        _almacen().mensaje(sesion, "asistente", r["respuesta"] or "Propuesta lista.")
        st.session_state["yaml_asistente"] = r
    r = st.session_state.get("yaml_asistente")
    if r and r.get("yaml"):
        st.markdown("**Propuesta del asistente**" + (" (corregida una vez por errores de esquema)" if r["reparado"] else ""))
        if r["errores"]:
            st.warning("Aun no pasa el esquema ODCS: " + "; ".join(r["errores"][:5]))
        else:
            st.success("Pasa el esquema ODCS. La revision previa completa se hace en el editor.")
        st.code(r["yaml"], language="yaml")
        if st.button("Usar como borrador", type="primary"):
            crear_borrador(r["yaml"], "asistente")
            st.session_state.pop("yaml_asistente", None)
            ir_al_editor()


def _tab_version():
    vig = vigentes()
    if not vig:
        st.info("No hay contratos vigentes para versionar.")
        return
    elegido = st.selectbox("Contrato vigente", [v["contrato_id"] for v in vig])
    parte = st.radio("Tipo de cambio", ["menor", "parche", "mayor"], horizontal=True,
                     help="Menor: agrega sin romper. Parche: corrige texto. Mayor: rompe a los consumidores.")
    v = next(x for x in vig if x["contrato_id"] == elegido)
    nueva = flujo.subir_version(v["version"], parte)
    st.markdown("Version vigente **" + v["version"] + "**, nueva version **" + nueva + "**.")
    if st.button("Crear nueva version", type="primary"):
        datos = yaml.safe_load(v["yaml"])
        datos["version"] = nueva
        crear_borrador(plantilla.a_yaml(datos), "nueva_version", version_base=v["version"])
        ir_al_editor()


def pagina_escribir():
    st.title("01 Escribir")
    st.caption("Cuatro maneras de empezar; todas terminan en el mismo contrato ODCS.")
    t1, t2, t3, t4 = st.tabs(["Plantilla o Excel", "Desde una tabla de Unity Catalog", "Con el asistente", "Nueva version"])
    with t1:
        _tab_plantilla()
    with t2:
        _tab_tabla()
    with t3:
        _tab_asistente()
    with t4:
        _tab_version()


def _panel_revision(rev):
    st.markdown("#### Revision previa")
    if not rev.valido:
        st.error("El YAML no se pudo leer: " + str(rev.error))
        return
    st.markdown(chip(rev.resultado) + " " + html.escape(revision.resumen_texto(rev)), unsafe_allow_html=True)
    for h in rev.hallazgos:
        icono = revision.ICONO.get(h["estado"], "")
        codigo = " (" + h["codigo"] + ")" if h.get("codigo") else ""
        ia = " · evidencia de IA, no decide" if h.get("es_evidencia_ia") else ""
        st.markdown(icono + " **" + html.escape(h["regla_id"].capitalize()) + "**" + codigo + ": "
                    + html.escape(h["mensaje"]) + ia)
    if rev.diferencias:
        with st.expander("Que cambia frente a la version vigente", expanded=True):
            for d in rev.diferencias:
                st.markdown("- " + html.escape(d))
    if rev.dependientes:
        with st.expander("Impacto: activos que dependen de este cambio", expanded=True):
            for d in rev.dependientes:
                st.markdown("- " + html.escape(str(d.get("nombre"))) + " (" + html.escape(str(d.get("tipo"))) + ", via "
                            + html.escape(str(d.get("via"))) + ")")
    nota_fuente("Reglas del COE en politicas/, las mismas que usa el control del CI. Nivel calculado: " + rev.nivel + ".")


def pagina_editor():
    st.title("02 Revisar")
    try:
        borradores = _almacen().listar()
    except Exception as exc:
        error("No se pudo leer Lakebase", exc)
        return
    if not borradores:
        st.info("No hay borradores. Empiece en Escribir.")
        return
    ids = [b["borrador_id"] for b in borradores]
    sel = st.session_state.get("borrador_sel")
    indice = ids.index(sel) if sel in ids else 0
    bid = st.selectbox("Borrador", ids, index=indice, format_func=lambda i: next(
        b["contrato_id"] + " v" + b["version"] + " · " + flujo.ETIQUETA_ESTADO.get(b["estado"], b["estado"])
        for b in borradores if b["borrador_id"] == i))
    st.session_state["borrador_sel"] = bid
    b = _almacen().obtener(bid)
    editable = flujo.puede_editar(b)
    rol = rol_actual()
    st.markdown(chip(b["estado"]) + " origen: " + html.escape(b["origen"]) + " · autor: " + html.escape(str(b["autor"])),
                unsafe_allow_html=True)
    for d in flujo.ronda(_almacen(), b) if b["estado"] == "rechazado" else []:
        if d["decision"] == "rechazado":
            st.warning(revision.ETIQUETA_ROL.get(d["rol"], d["rol"]) + " rechazo: " + str(d.get("comentario")))
    izq, der = st.columns([3, 2])
    with izq:
        texto = st.text_area("Contrato (YAML ODCS v3.1)", value=b["yaml"], height=620, disabled=not editable,
                             key="yaml_" + bid)
        c1, c2, c3, c4 = st.columns(4)
        if c1.button("Guardar", disabled=not editable):
            _almacen().actualizar(bid, yaml=texto)
            st.success("Guardado.")
        revisar = c2.button("Revisar ahora")
        c3.download_button("YAML", texto, b["contrato_id"] + ".odcs.yaml", "text/yaml")
        try:
            c4.download_button("Excel", plantilla.a_excel(yaml.safe_load(texto) or {}), b["contrato_id"] + ".xlsx")
        except Exception:
            c4.caption("Excel no disponible")
    with der:
        rev = revision.Revision.desde_dict(b["revision"]) if b.get("revision") and not revisar else None
        if rev is None or texto != b["yaml"]:
            with st.spinner("Corriendo las reglas del COE..."):
                try:
                    rev = revisar_texto(texto, b["contrato_id"])
                except Exception as exc:
                    error("La revision no pudo correr", exc)
                    return
            if editable:
                _almacen().actualizar(bid, yaml=texto, revision=rev.a_dict(), nivel=rev.nivel, ruta=rev.ruta)
        _panel_revision(rev)
        puede = editable and rol[0] == "productor" and not rev.bloqueado
        if st.button("Enviar a aprobacion", type="primary", disabled=not puede):
            try:
                ruta = _archivos().subir(arch.ruta_version(b["contrato_id"], b["version"], bid), texto.encode("utf-8"))
                _almacen().actualizar(bid, archivo=ruta)
            except Exception:
                LOG.exception("No se pudo congelar la version en el Volume")
            try:
                flujo.enviar(_almacen(), _almacen().obtener(bid), rev, rol[2], usuario_real())
                st.success("Enviado. Aprueba: " + " y ".join(revision.ETIQUETA_ROL.get(r, r) for r in rev.ruta))
            except flujo.ErrorFlujo as exc:
                st.error(str(exc))
        if editable and rol[0] != "productor":
            st.caption("Solo el productor envia a aprobacion. Cambie 'Ver como' en la barra lateral.")


def pagina_bandeja():
    st.title("03 Aprobar")
    rol = rol_actual()
    if rol[0] not in (revision.ROL_HUB, revision.ROL_CUSTODIO):
        st.info("La bandeja es del Hub de Productivizacion y del Custodio de datos. Cambie 'Ver como' en la barra lateral.")
        return
    try:
        en_revision = _almacen().listar(estados=["en_revision"])
    except Exception as exc:
        error("No se pudo leer la bandeja", exc)
        return
    mios = [b for b in en_revision if rol[0] in flujo.pendientes(_almacen(), b)]
    st.caption(str(len(mios)) + " pendiente(s) para " + rol[1] + ".")
    if not mios:
        st.success("No hay nada pendiente para este rol.")
    for b in mios:
        rev = revision.Revision.desde_dict(b.get("revision"))
        with st.expander(b["contrato_id"] + " v" + b["version"] + " · " + rev.nivel + " · de " + str(b["autor"]),
                         expanded=True):
            st.markdown("**Aprueban:** " + " y ".join(revision.ETIQUETA_ROL.get(r, r) for r in rev.ruta)
                        + " · **pendiente:** " + " y ".join(revision.ETIQUETA_ROL.get(r, r)
                                                           for r in flujo.pendientes(_almacen(), b)))
            _panel_revision(rev)
            with st.expander("Contrato completo"):
                st.code(b["yaml"], language="yaml")
            comentario = st.text_area("Comentario para el productor", key="com_" + b["borrador_id"])
            c1, c2 = st.columns(2)
            for col, decision, etiqueta, tipo in ((c1, "aprobado", "Aprobar", "primary"), (c2, "rechazado", "Rechazar", "secondary")):
                if col.button(etiqueta, key=decision + b["borrador_id"], type=tipo):
                    try:
                        estado = flujo.decidir(_almacen(), b, rol[0], decision, comentario, rol[2], usuario_real(), True)
                        st.success("Registrado: " + flujo.ETIQUETA_ESTADO.get(estado, estado))
                        st.rerun()
                    except flujo.ErrorFlujo as exc:
                        st.error(str(exc))


def _github():
    token = entrega.token_desde_secreto(_cliente(), config.SECRET_SCOPE, config.CLAVE_GITHUB)
    return entrega.GitHub(config.github_repo(), token)


def pagina_entrega():
    st.title("04 Entregar")
    st.markdown("El Estudio abre el pull request por el productor. **Su CI/CD corre igual que hoy** sobre ese PR.")
    try:
        listos = _almacen().listar(estados=["aprobado", "en_pr", "integrado", "desplegado"])
    except Exception as exc:
        error("No se pudo leer Lakebase", exc)
        return
    if not listos:
        st.info("No hay contratos aprobados por entregar.")
        return
    for b in listos:
        with st.container(border=True):
            st.markdown("**" + html.escape(b["contrato_id"]) + " v" + html.escape(b["version"]) + "** " + chip(b["estado"]),
                        unsafe_allow_html=True)
            bid = b["borrador_id"]
            if b["estado"] == "aprobado":
                c1, c2 = st.columns(2)
                if c1.button("Crear pull request", key="pr_" + bid, type="primary"):
                    try:
                        gh = _github()
                        rev = b.get("revision") or {}
                        cuerpo = entrega.cuerpo_pr(b, rev, _almacen().decisiones(bid), revision.ETIQUETA_ROL)
                        rama = entrega.nombre_rama(b["contrato_id"], b["version"], bid)
                        pr = gh.crear_pr(entrega.ruta_contrato(b["contrato_id"]), b["yaml"], rama,
                                         b["contrato_id"] + " v" + b["version"] + " (aprobado en el Estudio)", cuerpo,
                                         b["contrato_id"] + " v" + b["version"] + ": aprobado en el Estudio de contratos")
                        _almacen().actualizar(bid, estado="en_pr", pr_numero=pr["numero"], pr_url=pr["url"],
                                              pr_rama=pr["rama"], pr_estado="abierto")
                        _almacen().evento(bid, "pr_creado", {"pr": pr["numero"]}, rol_actual()[2], usuario_real())
                        st.rerun()
                    except Exception as exc:
                        error("No se pudo crear el PR (use Descargar YAML como alternativa)", exc)
                c2.download_button("Descargar YAML", b["yaml"], b["contrato_id"] + ".odcs.yaml", key="dl_" + bid)
            if b.get("pr_url"):
                st.markdown("Pull request [#" + str(b["pr_numero"]) + "](" + b["pr_url"] + ") · rama " + str(b["pr_rama"]))
            if b["estado"] in ("en_pr", "integrado"):
                if st.button("Actualizar estado del CI/CD", key="est_" + bid):
                    try:
                        estado = _github().estado(b["pr_numero"])
                        st.session_state["ci_" + bid] = estado
                        if estado["estado"] == "integrado" and b["estado"] == "en_pr":
                            _almacen().actualizar(bid, estado="integrado", pr_estado="integrado")
                            _almacen().evento(bid, "integrado", {"pr": b["pr_numero"]}, rol_actual()[2], usuario_real())
                    except Exception as exc:
                        error("No se pudo leer el PR", exc)
                ci = st.session_state.get("ci_" + bid)
                if ci:
                    st.dataframe([{"check": c["nombre"], "estado": c["estado"], "conclusion": c["conclusion"]}
                                  for c in ci["checks"]] + [{"check": s["nombre"], "estado": s["estado"],
                                                             "conclusion": s.get("detalle")} for s in ci["estados"]],
                                 hide_index=True, use_container_width=True)
                    nota_fuente("Lectura de solo lectura del PR en GitHub. El Estudio no cambia su CI/CD.")
            if b["estado"] == "integrado":
                fila = _servicios().metadatos.version_registrada(b["contrato_id"], b["version"])
                if fila:
                    _almacen().actualizar(bid, estado="desplegado")
                    _almacen().evento(bid, "desplegado", {"ambiente": config.ambiente()}, rol_actual()[2], usuario_real())
                    st.success("Desplegado en " + config.ambiente() + ". Ya se puede publicar la ficha.")
                else:
                    st.info("Integrado. Esperando que su CI/CD despliegue la version en " + config.ambiente() + ".")


@st.fragment(run_every="6s")
def _seguimiento_run(clave, al_terminar=None):
    run_id = st.session_state.get(clave)
    if not run_id:
        return
    try:
        vida, resultado = estado_run(run_id)
    except Exception as exc:
        st.caption("No se pudo leer el job: " + str(exc)[:120])
        return
    if vida in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
        if resultado == "SUCCESS":
            st.success("Job terminado correctamente.")
            if al_terminar:
                al_terminar()
        else:
            st.error("El job termino con " + str(resultado or vida) + ".")
        st.session_state.pop(clave, None)
    else:
        st.info("Job en curso: " + vida.lower())


def _fichas():
    s = _servicios()
    try:
        return s.ejecutor.ejecutar(
            "SELECT contrato_id, version, titulo, ficha_json, CAST(publicado_en AS STRING) AS publicado_en "
            "FROM IDENTIFIER(:t) WHERE ambiente = :a QUALIFY ROW_NUMBER() OVER (PARTITION BY contrato_id "
            "ORDER BY publicado_en DESC) = 1 ORDER BY contrato_id",
            {"t": s.contexto.tabla_gobierno("fichas"), "a": config.ambiente()})
    except Exception as exc:  # la tabla de fichas aparece con la primera publicacion
        LOG.info("Sin fichas todavia: %s", type(exc).__name__)
        return []


def _tarjeta_ficha(f):
    ficha = json.loads(f["ficha_json"])
    estado = ficha.get("cumplimiento")
    cabecera = "<h4>" + html.escape(str(ficha.get("titulo"))) + "</h4>"
    chips = chip("publicado") + '<span class="chip" style="background:#EEEDE9">Contrato v' + html.escape(
        str(ficha.get("version"))) + "</span>" + (chip(estado) if estado in COLOR_ESTADO else "")
    filas = [("Dominio", ficha.get("dominio")), ("Responsable", ficha.get("responsable")),
             ("Disponibilidad objetivo", (str(ficha.get("slo_disponibilidad")) + "%") if ficha.get("slo_disponibilidad") else ""),
             ("Usos permitidos", ", ".join(str(u) for u in ficha.get("usos_permitidos") or []))]
    tablas = "".join("<li>" + html.escape(str(t.get("tabla"))) + ": " + html.escape(str(t.get("descripcion") or ""))
                     + (" · lista antes de las " + html.escape(str(t["disponible_antes_de"])) if t.get("disponible_antes_de") else "")
                     + "</li>" for t in ficha.get("tablas") or [])
    cuerpo = "".join("<div><b>" + html.escape(k) + ":</b> " + html.escape(str(v or "")) + "</div>" for k, v in filas)
    st.markdown('<div class="tarjeta">' + cabecera + chips + "<p>" + html.escape(str(ficha.get("descripcion"))) + "</p>"
                + cuerpo + "<ul>" + tablas + "</ul></div>", unsafe_allow_html=True)
    return ficha


def pagina_publicar():
    st.title("05 Publicar")
    st.markdown("Cuando la version aprobada ya esta desplegada, el Estudio publica la ficha y genera las salidas para "
                "Monte Carlo y el Marketplace privado. **Ver la ficha no da acceso a los datos.**")
    rol = rol_actual()
    try:
        listos = _almacen().listar(estados=["desplegado"])
    except Exception as exc:
        error("No se pudo leer Lakebase", exc)
        return
    for b in listos:
        with st.container(border=True):
            st.markdown("**" + html.escape(b["contrato_id"]) + " v" + html.escape(b["version"]) + "** " + chip(b["estado"]),
                        unsafe_allow_html=True)
            if st.button("Publicar ficha", key="pub_" + b["borrador_id"], type="primary", disabled=rol[0] != "hub"):
                decisiones = [{"rol": d["rol"], "persona": d["persona"], "decidido_en": str(d["decidido_en"])[:16]}
                              for d in _almacen().decisiones(b["borrador_id"]) if d["decision"] == "aprobado"]
                try:
                    run = _cliente().jobs.run_now(int(config_job("publicar")), job_parameters={
                        "contrato": b["contrato_id"], "version": b["version"], "borrador": b["borrador_id"],
                        "aprobaciones": json.dumps(decisiones), "persona": rol[2]})
                    st.session_state["run_pub_" + b["borrador_id"]] = run.run_id
                    _almacen().evento(b["borrador_id"], "publicacion_lanzada", {"run": run.run_id}, rol[2], usuario_real())
                except Exception as exc:
                    error("No se pudo lanzar la publicacion", exc)
            if rol[0] != "hub":
                st.caption("Publica el Hub de Productivizacion.")
            _seguimiento_run("run_pub_" + b["borrador_id"],
                             al_terminar=lambda bid=b["borrador_id"]: _almacen().actualizar(bid, estado="publicado"))
    st.subheader("Fichas publicadas")
    fichas = _fichas()
    if not fichas:
        st.info("Todavia no hay fichas publicadas en este ambiente.")
    for f in fichas:
        ficha = _tarjeta_ficha(f)
        cid = ficha["contrato_id"]
        c1, c2, c3 = st.columns(3)
        if rol[0] == "consumidor":
            motivo = c1.text_input("Motivo del acceso", key="mot_" + cid)
            if c1.button("Solicitar acceso", key="sol_" + cid, type="primary", disabled=not motivo):
                _almacen().solicitar(cid, rol[2], usuario_real(), motivo)
                st.success("Solicitud enviada al responsable del producto.")
        for nombre, ruta, tipo in (("Monitores para Monte Carlo", "salidas/montecarlo/" + cid + "/" + ficha["version"] + ".yaml", "text/yaml"),
                                   ("Listing del Marketplace", "salidas/marketplace/" + cid + "/" + ficha["version"] + ".json", "application/json")):
            try:
                datos = _archivos().bajar(ruta)
                (c2 if "Monte" in nombre else c3).download_button(nombre, datos, ruta.split("/")[-1], tipo, key=ruta)
            except Exception:
                (c2 if "Monte" in nombre else c3).caption(nombre + ": no generado")
        if rol[0] in ("hub", "productor"):
            for s in _almacen().solicitudes(cid, estado="pendiente"):
                st.markdown("Solicitud de **" + html.escape(str(s["persona"])) + "**: " + html.escape(str(s["motivo"])))
                a1, a2 = st.columns(2)
                if a1.button("Aprobar acceso", key="ap_" + s["solicitud_id"]):
                    _almacen().decidir_solicitud(s["solicitud_id"], "aprobada", rol[2])
                    st.success("Aprobada: el consumidor entra al grupo de lectura del producto (en la demo no se cambia el grupo).")
                if a2.button("Rechazar", key="re_" + s["solicitud_id"]):
                    _almacen().decidir_solicitud(s["solicitud_id"], "rechazada", rol[2])


def config_job(nombre):
    import os
    valor = os.environ.get("ESTUDIO_JOB_" + nombre.upper())
    if not valor:
        raise RuntimeError("La app no tiene el job " + nombre + " configurado")
    return valor


def pagina_vigilar():
    st.title("06 Vigilar")
    st.markdown("El contrato se vigila en el ambiente: la tabla esta lista a la hora pactada y tan fresca como su "
                "frecuencia. **Si algo incumple, el Hub recibe la alerta.**")
    s = _servicios()
    if st.button("Revisar ahora", type="primary"):
        try:
            run = _cliente().jobs.run_now(int(config_job("vigilancia")))
            st.session_state["run_vig"] = run.run_id
        except Exception as exc:
            error("No se pudo lanzar la vigilancia", exc)
    _seguimiento_run("run_vig")
    try:
        filas = s.ejecutor.ejecutar(
            "SELECT contrato_id, version, tabla, regla, esperado, observado, estado, mensaje, "
            "CAST(evaluado_en AS STRING) AS evaluado_en FROM IDENTIFIER(:t) WHERE ambiente = :a AND evaluado_en = "
            "(SELECT MAX(evaluado_en) FROM IDENTIFIER(:t) WHERE ambiente = :a) ORDER BY contrato_id, tabla, regla",
            {"t": s.contexto.tabla_gobierno("cumplimiento"), "a": config.ambiente()})
    except Exception:
        filas = []
    if not filas:
        st.info("Aun no hay resultados de vigilancia. Use Revisar ahora o espere la corrida programada.")
        return
    cuenta = {}
    for f in filas:
        cuenta[f["estado"]] = cuenta.get(f["estado"], 0) + 1
    c = st.columns(3)
    c[0].metric("Cumple", cuenta.get("cumple", 0))
    c[1].metric("Incumple", cuenta.get("incumple", 0))
    c[2].metric("Pendiente", cuenta.get("pendiente", 0))
    nota_fuente("Fuente: job de vigilancia sobre el historial de cada tabla. Ultima evaluacion: "
                + str(filas[0]["evaluado_en"])[:16] + " UTC.")
    tabla = ["<tr><th>Contrato</th><th>Tabla</th><th>Regla</th><th>Esperado</th><th>Observado</th><th>Estado</th></tr>"]
    for f in filas:
        tabla.append("<tr><td>%s v%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            html.escape(f["contrato_id"]), html.escape(f["version"]), html.escape(f["tabla"]), html.escape(f["regla"]),
            html.escape(f["esperado"]), html.escape(f["observado"]), chip(f["estado"])))
    st.markdown('<table style="width:100%">' + "".join(tabla) + "</table>", unsafe_allow_html=True)
    alertas = [f for f in filas if f["estado"] == "incumple"]
    if alertas:
        st.subheader("Alertas al Hub de Productivizacion")
        for f in alertas:
            st.error(f["contrato_id"] + " · " + f["tabla"] + ": " + f["mensaje"])
        nota_fuente("La alerta SQL del Estudio envia estos incumplimientos por correo al Hub.")


PAGINAS = {
    "inicio": st.Page(pagina_inicio, title="Inicio", icon=":material/home:", default=True),
    "escribir": st.Page(pagina_escribir, title="01 Escribir", icon=":material/edit_note:"),
    "editor": st.Page(pagina_editor, title="02 Revisar", icon=":material/fact_check:"),
    "bandeja": st.Page(pagina_bandeja, title="03 Aprobar", icon=":material/approval:"),
    "entrega": st.Page(pagina_entrega, title="04 Entregar", icon=":material/merge:"),
    "publicar": st.Page(pagina_publicar, title="05 Publicar", icon=":material/storefront:"),
    "vigilar": st.Page(pagina_vigilar, title="06 Vigilar", icon=":material/monitoring:"),
}
if __name__ == "__main__":  # Streamlit corre el script principal como __main__; las pruebas importan las paginas
    st.navigation(list(PAGINAS.values())).run()
