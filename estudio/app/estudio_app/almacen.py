"""Estado del flujo del Estudio en Lakebase: borradores, decisiones, mensajes, eventos y solicitudes de acceso.

Acceso con SQLAlchemy Core (sin SQL de escritura a mano). El esquema lo crean las migraciones de lakebase/migrations,
que aplica la app al arrancar. La credencial de Lakebase es un token OAuth de corta duracion que se renueva solo.
Las pruebas usan el mismo Almacen sobre SQLite en memoria."""

import datetime
import os
import threading
import time
import uuid

from sqlalchemy import (JSON, BigInteger, Boolean, Column, DateTime, Integer, MetaData, Table, Text, create_engine,
                        insert, select, update)

META = MetaData(schema="estudio")
_ID_AUTO = BigInteger().with_variant(Integer, "sqlite")

BORRADORES = Table(
    "borradores", META,
    Column("borrador_id", Text, primary_key=True), Column("contrato_id", Text, nullable=False),
    Column("version", Text, nullable=False), Column("titulo", Text), Column("origen", Text, nullable=False),
    Column("yaml", Text, nullable=False), Column("estado", Text, nullable=False), Column("autor", Text),
    Column("version_base", Text), Column("nivel", Text), Column("revision", JSON), Column("ruta", JSON),
    Column("archivo", Text), Column("pr_numero", Integer), Column("pr_url", Text), Column("pr_rama", Text),
    Column("pr_estado", Text), Column("creado_en", DateTime(timezone=True)),
    Column("actualizado_en", DateTime(timezone=True)))
DECISIONES = Table(
    "decisiones", META,
    Column("decision_id", Text, primary_key=True), Column("borrador_id", Text, nullable=False),
    Column("rol", Text, nullable=False), Column("decision", Text, nullable=False), Column("comentario", Text),
    Column("persona", Text), Column("usuario", Text), Column("modo_demo", Boolean, nullable=False),
    Column("decidido_en", DateTime(timezone=True)))
MENSAJES = Table(
    "mensajes", META,
    Column("mensaje_id", _ID_AUTO, primary_key=True, autoincrement=True), Column("sesion", Text, nullable=False),
    Column("rol", Text, nullable=False), Column("contenido", Text, nullable=False),
    Column("creado_en", DateTime(timezone=True)))
EVENTOS = Table(
    "eventos", META,
    Column("evento_id", _ID_AUTO, primary_key=True, autoincrement=True), Column("borrador_id", Text),
    Column("tipo", Text, nullable=False), Column("detalle", JSON), Column("persona", Text), Column("usuario", Text),
    Column("ocurrido_en", DateTime(timezone=True)))
SOLICITUDES = Table(
    "solicitudes", META,
    Column("solicitud_id", Text, primary_key=True), Column("contrato_id", Text, nullable=False),
    Column("persona", Text), Column("usuario", Text), Column("motivo", Text), Column("estado", Text, nullable=False),
    Column("decidida_por", Text), Column("creada_en", DateTime(timezone=True)), Column("decidida_en", DateTime(timezone=True)))

EDITABLES = ("contrato_id", "version", "titulo", "yaml", "estado", "version_base", "nivel", "revision", "ruta",
             "archivo", "pr_numero", "pr_url", "pr_rama", "pr_estado")


def ahora():
    return datetime.datetime.now(datetime.timezone.utc)


def nuevo_id():
    return uuid.uuid4().hex[:12]


class CredencialLakebase:
    """Token OAuth para Lakebase. Con la ruta del endpoint se pide una credencial de base de datos; sin ella se usa
    el token OAuth del workspace de la propia identidad (el SDK lo renueva). Renovado antes de su hora de vida."""

    def __init__(self, cliente, endpoint=None, renovar_cada_s=2700):
        self.cliente, self.endpoint, self.renovar = cliente, endpoint, renovar_cada_s
        self._token, self._emitido = None, 0.0
        self._lock = threading.Lock()

    def token(self):
        if not self.endpoint:
            cabecera = self.cliente.config.authenticate().get("Authorization", "")
            return cabecera.split(" ", 1)[1] if " " in cabecera else cabecera
        with self._lock:
            if self._token is None or time.time() - self._emitido > self.renovar:
                self._token = self.cliente.postgres.generate_database_credential(endpoint=self.endpoint).token
                self._emitido = time.time()
            return self._token


def engine_lakebase(cliente):
    """Engine de SQLAlchemy sobre Lakebase con las variables que inyecta el recurso postgres de la app
    (PGHOST, PGPORT, PGDATABASE, PGUSER, PGSSLMODE; LAKEBASE_ENDPOINT si existe)."""
    import psycopg
    cred = CredencialLakebase(cliente, os.environ.get("LAKEBASE_ENDPOINT"))

    def conectar():
        return psycopg.connect(host=os.environ["PGHOST"], port=int(os.environ.get("PGPORT", "5432")),
                               dbname=os.environ["PGDATABASE"], user=os.environ["PGUSER"], password=cred.token(),
                               sslmode=os.environ.get("PGSSLMODE", "require"), connect_timeout=30)

    return create_engine("postgresql+psycopg://", creator=conectar, pool_pre_ping=True, pool_recycle=1800,
                         pool_size=3, max_overflow=4)


class Almacen:
    def __init__(self, engine, traducir_esquema=None):
        self.engine = engine.execution_options(schema_translate_map=traducir_esquema) if traducir_esquema else engine

    # ---------------------------------------------------------------- borradores
    def crear_borrador(self, contrato_id, version, origen, yaml_texto, autor, titulo=None, version_base=None):
        bid, t = nuevo_id(), ahora()
        with self.engine.begin() as c:
            c.execute(insert(BORRADORES).values(
                borrador_id=bid, contrato_id=contrato_id, version=version, titulo=titulo, origen=origen,
                yaml=yaml_texto, estado="borrador", autor=autor, version_base=version_base, creado_en=t,
                actualizado_en=t))
        return bid

    def actualizar(self, borrador_id, **campos):
        for k in campos:
            if k not in EDITABLES:
                raise ValueError("Campo no editable: " + k)
        if not campos:
            return
        with self.engine.begin() as c:
            c.execute(update(BORRADORES).where(BORRADORES.c.borrador_id == borrador_id)
                      .values(actualizado_en=ahora(), **campos))

    def obtener(self, borrador_id):
        with self.engine.connect() as c:
            fila = c.execute(select(BORRADORES).where(BORRADORES.c.borrador_id == borrador_id)).mappings().first()
        return dict(fila) if fila else None

    def listar(self, estados=None, contrato_id=None, limite=200):
        q = select(BORRADORES)
        if estados:
            q = q.where(BORRADORES.c.estado.in_(list(estados)))
        if contrato_id:
            q = q.where(BORRADORES.c.contrato_id == contrato_id)
        q = q.order_by(BORRADORES.c.actualizado_en.desc()).limit(limite)
        with self.engine.connect() as c:
            return [dict(f) for f in c.execute(q).mappings()]

    # ---------------------------------------------------------------- decisiones
    def decidir(self, borrador_id, rol, decision, comentario, persona, usuario, modo_demo):
        fila = {"decision_id": nuevo_id(), "borrador_id": borrador_id, "rol": rol, "decision": decision,
                "comentario": comentario, "persona": persona, "usuario": usuario, "modo_demo": bool(modo_demo),
                "decidido_en": ahora()}
        with self.engine.begin() as c:
            c.execute(insert(DECISIONES).values(**fila))
        return fila

    def decisiones(self, borrador_id):
        q = select(DECISIONES).where(DECISIONES.c.borrador_id == borrador_id).order_by(DECISIONES.c.decidido_en)
        with self.engine.connect() as c:
            return [dict(f) for f in c.execute(q).mappings()]

    # ---------------------------------------------------------------- eventos y mensajes
    def evento(self, borrador_id, tipo, detalle=None, persona=None, usuario=None):
        with self.engine.begin() as c:
            c.execute(insert(EVENTOS).values(borrador_id=borrador_id, tipo=tipo, detalle=detalle or {}, persona=persona,
                                             usuario=usuario, ocurrido_en=ahora()))

    def eventos(self, borrador_id=None, limite=50):
        q = select(EVENTOS)
        if borrador_id:
            q = q.where(EVENTOS.c.borrador_id == borrador_id)
        q = q.order_by(EVENTOS.c.evento_id.desc()).limit(limite)
        with self.engine.connect() as c:
            return [dict(f) for f in c.execute(q).mappings()]

    def mensaje(self, sesion, rol, contenido):
        with self.engine.begin() as c:
            c.execute(insert(MENSAJES).values(sesion=sesion, rol=rol, contenido=contenido, creado_en=ahora()))

    def mensajes(self, sesion):
        q = select(MENSAJES).where(MENSAJES.c.sesion == sesion).order_by(MENSAJES.c.mensaje_id)
        with self.engine.connect() as c:
            return [dict(f) for f in c.execute(q).mappings()]

    # ---------------------------------------------------------------- solicitudes de acceso
    def solicitar(self, contrato_id, persona, usuario, motivo):
        sid = nuevo_id()
        with self.engine.begin() as c:
            c.execute(insert(SOLICITUDES).values(solicitud_id=sid, contrato_id=contrato_id, persona=persona,
                                                 usuario=usuario, motivo=motivo, estado="pendiente", creada_en=ahora()))
        return sid

    def solicitudes(self, contrato_id=None, estado=None):
        q = select(SOLICITUDES)
        if contrato_id:
            q = q.where(SOLICITUDES.c.contrato_id == contrato_id)
        if estado:
            q = q.where(SOLICITUDES.c.estado == estado)
        q = q.order_by(SOLICITUDES.c.creada_en.desc()).limit(100)
        with self.engine.connect() as c:
            return [dict(f) for f in c.execute(q).mappings()]

    def decidir_solicitud(self, solicitud_id, estado, decidida_por):
        with self.engine.begin() as c:
            c.execute(update(SOLICITUDES).where(SOLICITUDES.c.solicitud_id == solicitud_id)
                      .values(estado=estado, decidida_por=decidida_por, decidida_en=ahora()))


def almacen_local():
    """Almacen sobre SQLite en memoria con el mismo esquema (modo de prueba, sin Lakebase)."""
    from sqlalchemy import event
    from sqlalchemy.pool import StaticPool
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _adjuntar(conn, _registro):
        conn.execute("ATTACH DATABASE ':memory:' AS estudio")

    META.create_all(engine)
    return Almacen(engine)
