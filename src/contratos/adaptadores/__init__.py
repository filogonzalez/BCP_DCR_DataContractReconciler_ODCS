"""Adaptadores detras de protocolos pequenos. Las implementaciones reales importan el SDK de forma perezosa.

Protocolos (sin herencia, por duck typing):
- EjecutorSQL: ejecutar(sql, parametros=None) -> list[dict]
- CatalogoUC: tabla_existe, columnas, etiquetas_tabla, etiquetas_columna, listar_tablas
- Linaje: filas(tabla_completa) -> list[dict] o None si no se puede leer
- Grupos: existe(nombre) -> bool
- Git: archivos_cambiados(base, head), listar(ref, carpeta), leer(ref, ruta)
- IA: similitud(texto_a, texto_b) -> float
"""

from contratos.adaptadores.ejecutor import SparkEjecutor, WarehouseEjecutor  # noqa: E402
