-- Esquemas de gobierno, compartidos por todos los ambientes, y del mock de Collibra. El catalogo ya existe y no se crea aqui.
CREATE SCHEMA IF NOT EXISTS {catalogo_gob}.{esquema_gobierno} COMMENT 'Evidencia, registro y control de contratos de datos.';
CREATE SCHEMA IF NOT EXISTS {catalogo_gob}.{esquema_collibra} COMMENT 'Mock de Collibra para el demo: glosario y activos de negocio.';
