-- Etiquetas de frecuencia en tablas core y de dato personal en columnas personales.
ALTER TABLE {core}.agencias SET TAGS ('bcp_frecuencia' = 'mensual');
ALTER TABLE {core}.clientes SET TAGS ('bcp_frecuencia' = 'diaria');
ALTER TABLE {core}.cuentas SET TAGS ('bcp_frecuencia' = 'diaria');
ALTER TABLE {core}.movimiento_core SET TAGS ('bcp_frecuencia' = 'diaria');
ALTER TABLE {core}.movimiento_intradia SET TAGS ('bcp_frecuencia' = 'horaria');
ALTER TABLE {core}.consumos_tarjeta SET TAGS ('bcp_frecuencia' = 'diaria');
ALTER TABLE {core}.clientes ALTER COLUMN nombre_completo SET TAGS ('bcp_dato_personal' = 'true');
ALTER TABLE {core}.clientes ALTER COLUMN documento_identidad SET TAGS ('bcp_dato_personal' = 'true');
ALTER TABLE {core}.clientes ALTER COLUMN email SET TAGS ('bcp_dato_personal' = 'true');
ALTER TABLE {core}.clientes ALTER COLUMN telefono SET TAGS ('bcp_dato_personal' = 'true');
ALTER TABLE {core}.consumos_tarjeta ALTER COLUMN nombre_titular SET TAGS ('bcp_dato_personal' = 'true');
