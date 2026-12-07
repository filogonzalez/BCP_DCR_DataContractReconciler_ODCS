"""Vigilancia del contrato en el ambiente: la tabla esta lista a la hora pactada y tan fresca como su frecuencia.

Logica pura (sin Spark ni red): recibe las escrituras observadas de cada tabla y la hora actual, y devuelve un
resultado por tabla y regla. El job de vigilancia obtiene las escrituras del historial Delta y guarda los resultados."""

import datetime

from estudio_app.salidas import VENTANA_FRECUENCIA_MIN, disponibilidad

LIMA = datetime.timezone(datetime.timedelta(hours=-5), "America/Lima")  # sin horario de verano desde 1994


def _props(lista):
    return {p.get("property"): p.get("value") for p in lista or [] if isinstance(p, dict)}


def _utc(t):
    return t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)


def _hora(texto):
    hh, _, mm = str(texto).partition(":")
    return datetime.time(int(hh), int(mm or 0))


def evaluar(contrato, escrituras, ahora):
    """contrato: dict ODCS. escrituras: {tabla: [datetime]} (UTC si no tienen zona). ahora: datetime.
    Devuelve [{contrato_id, version, tabla, regla, esperado, observado, estado, mensaje}]."""
    ahora = _utc(ahora)
    ahora_lima = ahora.astimezone(LIMA)
    hoy = ahora_lima.date()
    hora = disponibilidad(contrato)
    salida = []
    for t in contrato.get("schema") or []:
        nombre = t.get("name")
        marcas = sorted(_utc(m) for m in escrituras.get(nombre) or [])
        ultima = marcas[-1] if marcas else None
        base = {"contrato_id": contrato.get("id"), "version": contrato.get("version"), "tabla": nombre}
        frecuencia = str(_props(t.get("customProperties")).get("bcp.frecuencia") or "diaria")
        ventana = VENTANA_FRECUENCIA_MIN.get(frecuencia, 1560)
        if ultima is None:
            salida.append(dict(base, regla="frescura", esperado="escritura en los ultimos " + str(ventana) + " min",
                               observado="sin escrituras", estado="incumple", mensaje="La tabla nunca se cargo"))
        else:
            edad = int((ahora - ultima).total_seconds() // 60)
            estado = "cumple" if edad <= ventana else "incumple"
            salida.append(dict(base, regla="frescura", esperado="escritura en los ultimos " + str(ventana) + " min",
                               observado="ultima escritura hace " + str(edad) + " min", estado=estado,
                               mensaje=("Fresca segun su frecuencia " + frecuencia) if estado == "cumple"
                               else "Mas antigua que su frecuencia " + frecuencia))
        if hora.get(nombre):
            limite = datetime.datetime.combine(hoy, _hora(hora[nombre]), tzinfo=LIMA)
            de_hoy = [m.astimezone(LIMA) for m in marcas if m.astimezone(LIMA).date() == hoy]
            a_tiempo = [m for m in de_hoy if m <= limite]
            esperado = "lista antes de las " + hora[nombre] + " (Lima)"
            if a_tiempo:
                estado, observado, mensaje = "cumple", "cargada a las " + a_tiempo[0].strftime("%H:%M"), "A tiempo"
            elif ahora_lima < limite:
                estado, observado, mensaje = "pendiente", "aun no se carga hoy", "Todavia esta en plazo"
            elif de_hoy:
                estado, observado = "incumple", "cargada a las " + de_hoy[0].strftime("%H:%M")
                mensaje = "Llego tarde: no estuvo lista a las " + hora[nombre]
            else:
                estado, observado = "incumple", "sin carga hoy"
                mensaje = "No estuvo lista a las " + hora[nombre] + ": alerta al Hub de Productivizacion"
            salida.append(dict(base, regla="disponibilidad", esperado=esperado, observado=observado, estado=estado,
                               mensaje=mensaje))
    return salida


def resumen(resultados):
    estados = [r["estado"] for r in resultados]
    if "incumple" in estados:
        return "incumple"
    if "pendiente" in estados:
        return "pendiente"
    return "cumple" if estados else "sin_reglas"
