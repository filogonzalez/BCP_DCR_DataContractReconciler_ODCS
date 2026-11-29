-- Datos ficticios deterministas del esquema core. Valores derivados de hash y relativos a current_date().
INSERT OVERWRITE {core}.agencias
SELECT * FROM VALUES
  ('AG01', 'Agencia Lima', 'Lima Metropolitana'),
  ('AG02', 'Agencia Arequipa', 'Sur'),
  ('AG03', 'Agencia Trujillo', 'Norte'),
  ('AG04', 'Agencia Cusco', 'Sur'),
  ('AG05', 'Agencia Piura', 'Norte'),
  ('AG06', 'Agencia Chiclayo', 'Norte'),
  ('AG07', 'Agencia Ica', 'Sur'),
  ('AG08', 'Agencia Huancayo', 'Centro'),
  ('AG09', 'Agencia Tacna', 'Sur'),
  ('AG10', 'Agencia Puno', 'Sur'),
  ('AG11', 'Agencia Iquitos', 'Oriente'),
  ('AG12', 'Agencia Cajamarca', 'Norte')
AS agencias(agencia_id, nombre, region);

INSERT OVERWRITE {core}.clientes
WITH base AS (
  SELECT CAST(id + 1 AS BIGINT) AS k FROM range(1500)
),
partes AS (
  SELECT k,
    element_at(array('Carlos', 'Maria', 'Jose', 'Ana', 'Luis', 'Rosa', 'Miguel', 'Lucia', 'Jorge', 'Carmen', 'Pedro', 'Elena'), pmod(hash(k, 'nombre'), 12) + 1) AS nombre,
    element_at(array('Quispe', 'Mamani', 'Huaman', 'Flores', 'Rojas', 'Vargas', 'Chavez', 'Ramos', 'Castillo', 'Torres', 'Gutierrez', 'Paredes'), pmod(hash(k, 'apellido1'), 12) + 1) AS apellido1,
    element_at(array('Ccama', 'Huanca', 'Soto', 'Lopez', 'Cruz', 'Vilca', 'Puma', 'Ticona', 'Calla', 'Yupanqui', 'Mendoza', 'Aguilar'), pmod(hash(k, 'apellido2'), 12) + 1) AS apellido2,
    element_at(array('correo.ficticio.pe', 'mail.ficticio.pe', 'web.ficticio.pe'), pmod(hash(k, 'dominio'), 3) + 1) AS dominio
  FROM base
)
SELECT
  concat('CLI', lpad(CAST(k AS STRING), 6, '0')) AS cliente_id,
  concat(nombre, ' ', apellido1, ' ', apellido2) AS nombre_completo,
  CAST(10000000 + k * 7919 AS STRING) AS documento_identidad,
  concat(lower(nombre), '.', lower(apellido1), CAST(k AS STRING), '@', dominio) AS email,
  concat('9', lpad(CAST(pmod(hash(k, 'telefono'), 100000000) AS STRING), 8, '0')) AS telefono,
  CASE
    WHEN pmod(hash(k, 'segmento'), 10) < 6 THEN 'Masivo'
    WHEN pmod(hash(k, 'segmento'), 10) < 8 THEN 'Preferente'
    WHEN pmod(hash(k, 'segmento'), 10) < 9 THEN 'Premium'
    ELSE 'Pyme'
  END AS segmento,
  date_sub(current_date(), 400 + pmod(hash(k, 'alta'), 2600)) AS fecha_alta
FROM partes;

INSERT OVERWRITE {core}.cuentas
WITH base AS (
  SELECT concat('CTA', lpad(CAST(id + 1 AS STRING), 7, '0')) AS cuenta_id FROM range(2000)
),
asignada AS (
  SELECT cuenta_id,
    concat('CLI', lpad(CAST(pmod(hash(cuenta_id, 'cliente'), 1500) + 1 AS STRING), 6, '0')) AS cliente_id
  FROM base
)
SELECT
  a.cuenta_id,
  a.cliente_id,
  CASE WHEN pmod(hash(a.cuenta_id, 'tipo'), 10) < 6 THEN 'ahorros' ELSE 'corriente' END AS tipo_cuenta,
  CASE WHEN pmod(hash(a.cuenta_id, 'moneda'), 4) < 3 THEN 'PEN' ELSE 'USD' END AS moneda,
  concat('AG', lpad(CAST(
    CASE WHEN pmod(hash(a.cuenta_id, 'agencia'), 10) < 3 THEN 1
         ELSE pmod(hash(a.cuenta_id, 'agencia_resto'), 12) + 1
    END AS STRING), 2, '0')) AS agencia_id,
  date_add(cl.fecha_alta, pmod(hash(a.cuenta_id, 'apertura'), 30)) AS fecha_apertura,
  CAST(
    CASE WHEN pmod(hash(a.cuenta_id, 'grande'), 100) < 2
         THEN 800000 + pmod(hash(a.cuenta_id, 'saldo_grande'), 2200000)
         ELSE 300 + pmod(hash(a.cuenta_id, 'saldo'), 45000)
    END AS DECIMAL(18,2)) AS saldo_inicial,
  CASE
    WHEN pmod(hash(a.cuenta_id, 'estado'), 100) < 94 THEN 'activa'
    WHEN pmod(hash(a.cuenta_id, 'estado'), 100) < 98 THEN 'inactiva'
    ELSE 'bloqueada'
  END AS estado
FROM asignada a
JOIN {core}.clientes cl ON cl.cliente_id = a.cliente_id;

INSERT OVERWRITE {core}.movimiento_core
WITH dias AS (
  SELECT
    date_sub(current_date(), 60 - CAST(id AS INT)) AS fecha_proceso,
    CASE WHEN dayofweek(date_sub(current_date(), 60 - CAST(id AS INT))) IN (1, 7)
         THEN 2400 + pmod(hash(id, 'cantidad_fds'), 400)
         ELSE 4400 + pmod(hash(id, 'cantidad_laboral'), 600)
    END AS cantidad
  FROM range(60)
),
movs AS (
  SELECT d.fecha_proceso, n
  FROM dias d
  LATERAL VIEW explode(sequence(1, d.cantidad)) t AS n
),
base AS (
  SELECT concat('MOV', date_format(fecha_proceso, 'yyyyMMdd'), lpad(CAST(n AS STRING), 5, '0')) AS movimiento_id,
         fecha_proceso
  FROM movs
),
mov AS (
  SELECT
    movimiento_id,
    concat('CTA', lpad(CAST(pmod(hash(movimiento_id, 'cuenta'), 2000) + 1 AS STRING), 7, '0')) AS cuenta_id,
    timestampadd(MINUTE, (6 + pmod(hash(movimiento_id, 'hora'), 16)) * 60 + pmod(hash(movimiento_id, 'minuto'), 60), CAST(fecha_proceso AS TIMESTAMP)) AS fecha_hora,
    fecha_proceso,
    CASE WHEN pmod(hash(movimiento_id, 'grande'), 400) = 0
         THEN CAST(3000 + pmod(hash(movimiento_id, 'monto_grande'), 27000) AS DECIMAL(18,2))
         ELSE CAST((pmod(hash(movimiento_id, 'monto'), 38000) + 500) / 100.0 AS DECIMAL(18,2))
    END AS monto,
    CASE WHEN pmod(hash(movimiento_id, 'tipo'), 100) < 52 THEN 'abono' ELSE 'cargo' END AS tipo,
    element_at(array('Agencia', 'Banca movil', 'Banca por internet', 'Cajero automatico', 'Agente'), pmod(hash(movimiento_id, 'canal'), 5) + 1) AS canal
  FROM base
)
SELECT movimiento_id, cuenta_id, fecha_hora, fecha_proceso, monto, tipo, canal
FROM mov;

INSERT OVERWRITE {core}.movimiento_intradia
WITH dias AS (
  SELECT date_sub(current_date(), 2 - CAST(id AS INT)) AS fecha_proceso FROM range(3)
),
bloques AS (
  SELECT d.fecha_proceso, h.hora,
    CASE WHEN h.hora BETWEEN 6 AND 21
         THEN 110 + pmod(hash(d.fecha_proceso, h.hora, 'cantidad'), 40)
         ELSE 12 + pmod(hash(d.fecha_proceso, h.hora, 'cantidad_nocturna'), 8)
    END AS cantidad
  FROM dias d
  CROSS JOIN (SELECT id AS hora FROM range(24)) h
),
movs AS (
  SELECT b.fecha_proceso, b.hora, n
  FROM bloques b
  LATERAL VIEW explode(sequence(1, b.cantidad)) t AS n
),
base AS (
  SELECT concat('MIN', date_format(fecha_proceso, 'yyyyMMdd'), lpad(CAST(hora AS STRING), 2, '0'), lpad(CAST(n AS STRING), 4, '0')) AS movimiento_id,
         fecha_proceso, hora
  FROM movs
),
mov AS (
  SELECT
    movimiento_id,
    concat('CTA', lpad(CAST(pmod(hash(movimiento_id, 'cuenta'), 2000) + 1 AS STRING), 7, '0')) AS cuenta_id,
    timestampadd(MINUTE, hora * 60 + pmod(hash(movimiento_id, 'minuto'), 60), CAST(fecha_proceso AS TIMESTAMP)) AS fecha_hora,
    fecha_proceso,
    CASE WHEN pmod(hash(movimiento_id, 'grande'), 400) = 0
         THEN CAST(3000 + pmod(hash(movimiento_id, 'monto_grande'), 27000) AS DECIMAL(18,2))
         ELSE CAST((pmod(hash(movimiento_id, 'monto'), 38000) + 500) / 100.0 AS DECIMAL(18,2))
    END AS monto,
    CASE WHEN pmod(hash(movimiento_id, 'tipo'), 100) < 52 THEN 'abono' ELSE 'cargo' END AS tipo,
    element_at(array('Agencia', 'Banca movil', 'Banca por internet', 'Cajero automatico', 'Agente'), pmod(hash(movimiento_id, 'canal'), 5) + 1) AS canal
  FROM base
)
SELECT movimiento_id, cuenta_id, fecha_hora, fecha_proceso, monto, tipo, canal
FROM mov
WHERE fecha_hora <= current_timestamp();

INSERT OVERWRITE {core}.consumos_tarjeta
WITH dias AS (
  SELECT
    date_sub(current_date(), 60 - CAST(id AS INT)) AS fecha_proceso,
    CASE WHEN dayofweek(date_sub(current_date(), 60 - CAST(id AS INT))) IN (1, 7)
         THEN 1350 + pmod(hash(id, 'cantidad_fds'), 300)
         ELSE 1050 + pmod(hash(id, 'cantidad_laboral'), 250)
    END AS cantidad
  FROM range(60)
),
movs AS (
  SELECT d.fecha_proceso, n
  FROM dias d
  LATERAL VIEW explode(sequence(1, d.cantidad)) t AS n
),
base AS (
  SELECT concat('CON', date_format(fecha_proceso, 'yyyyMMdd'), lpad(CAST(n AS STRING), 5, '0')) AS consumo_id,
         fecha_proceso
  FROM movs
),
con_cliente AS (
  SELECT consumo_id, fecha_proceso,
    concat('CLI', lpad(CAST(pmod(hash(consumo_id, 'cliente'), 1500) + 1 AS STRING), 6, '0')) AS cliente_id
  FROM base
),
comercios AS (
  SELECT * FROM VALUES
    (0, 'Supermercado Los Andes', 'Supermercados'),
    (1, 'Market Plaza Norte', 'Supermercados'),
    (2, 'Restaurante El Mirador', 'Restaurantes'),
    (3, 'Polleria Don Pepe', 'Restaurantes'),
    (4, 'Estacion Sol Combustibles', 'Combustibles'),
    (5, 'Grifo Costa Azul', 'Combustibles'),
    (6, 'Farmacia Salud Total', 'Farmacias'),
    (7, 'Taxi App Lima', 'Transporte'),
    (8, 'Comunicaciones Andinas', 'Telecomunicaciones'),
    (9, 'Clinica San Gabriel', 'Salud'),
    (10, 'Instituto Tecnico del Valle', 'Educacion'),
    (11, 'Boutique Moda Andina', 'Ropa y calzado'),
    (12, 'Cine Plaza Sur', 'Entretenimiento'),
    (13, 'Hotel Costa Azul', 'Hoteles')
  AS c(idx, comercio, rubro)
),
con_comercio AS (
  SELECT cc.consumo_id, cc.cliente_id, cm.comercio, cm.rubro,
    CAST((pmod(hash(cc.consumo_id, 'monto'), 42000) + 200) / 100.0 AS DECIMAL(18,2)) AS monto,
    timestampadd(MINUTE, (7 + pmod(hash(cc.consumo_id, 'hora'), 16)) * 60 + pmod(hash(cc.consumo_id, 'minuto'), 60), CAST(cc.fecha_proceso AS TIMESTAMP)) AS fecha_hora
  FROM con_cliente cc
  JOIN comercios cm ON cm.idx = pmod(hash(cc.consumo_id, 'comercio'), 14)
)
SELECT
  x.consumo_id,
  concat('TJ', substr(x.cliente_id, 4)) AS tarjeta_id,
  x.cliente_id,
  cl.nombre_completo AS nombre_titular,
  x.comercio,
  x.rubro,
  x.monto,
  x.fecha_hora
FROM con_comercio x
JOIN {core}.clientes cl ON cl.cliente_id = x.cliente_id;
