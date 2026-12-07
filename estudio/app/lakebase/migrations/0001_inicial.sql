-- Esquema propio del Estudio en Lakebase. Lo crea y es dueno el service principal de la app al arrancar.
CREATE TABLE IF NOT EXISTS estudio.borradores (
  borrador_id TEXT PRIMARY KEY,
  contrato_id TEXT NOT NULL,
  version TEXT NOT NULL,
  titulo TEXT,
  origen TEXT NOT NULL,
  yaml TEXT NOT NULL,
  estado TEXT NOT NULL,
  autor TEXT,
  version_base TEXT,
  nivel TEXT,
  revision JSONB,
  ruta JSONB,
  archivo TEXT,
  pr_numero INTEGER,
  pr_url TEXT,
  pr_rama TEXT,
  pr_estado TEXT,
  creado_en TIMESTAMPTZ NOT NULL DEFAULT now(),
  actualizado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS borradores_contrato ON estudio.borradores (contrato_id, actualizado_en);

CREATE TABLE IF NOT EXISTS estudio.decisiones (
  decision_id TEXT PRIMARY KEY,
  borrador_id TEXT NOT NULL REFERENCES estudio.borradores (borrador_id),
  rol TEXT NOT NULL,
  decision TEXT NOT NULL,
  comentario TEXT,
  persona TEXT,
  usuario TEXT,
  modo_demo BOOLEAN NOT NULL DEFAULT false,
  decidido_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS estudio.mensajes (
  mensaje_id BIGSERIAL PRIMARY KEY,
  sesion TEXT NOT NULL,
  rol TEXT NOT NULL,
  contenido TEXT NOT NULL,
  creado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS estudio.eventos (
  evento_id BIGSERIAL PRIMARY KEY,
  borrador_id TEXT,
  tipo TEXT NOT NULL,
  detalle JSONB,
  persona TEXT,
  usuario TEXT,
  ocurrido_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS estudio.solicitudes (
  solicitud_id TEXT PRIMARY KEY,
  contrato_id TEXT NOT NULL,
  persona TEXT,
  usuario TEXT,
  motivo TEXT,
  estado TEXT NOT NULL,
  decidida_por TEXT,
  creada_en TIMESTAMPTZ NOT NULL DEFAULT now(),
  decidida_en TIMESTAMPTZ
);
