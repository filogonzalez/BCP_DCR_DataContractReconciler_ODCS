"""Prueba de humo de la interfaz del Estudio con streamlit.testing (AppTest), contra Unity Catalog real y con el
estado del flujo en SQLite en memoria (no toca el Lakebase de la app).

1. Dibuja cada pagina con cada rol y falla si alguna lanza una excepcion.
2. Recorre un flujo: el productor envia una nueva version, el Hub la aprueba y la entrega ofrece el PR."""

import argparse
import logging
import os
import sys

LOG = logging.getLogger("estudio.prueba_ui")
PAGINAS = ("pagina_inicio", "pagina_escribir", "pagina_editor", "pagina_bandeja", "pagina_entrega", "pagina_publicar",
           "pagina_vigilar")
GUION = '''
import sys
sys.path.insert(0, {app!r})
import app
app.{pagina}()
'''


def _correr(AppTest, app_dir, pagina, rol, extra=None):
    at = AppTest.from_string(GUION.format(app=app_dir, pagina=pagina), default_timeout=240)
    at.session_state["rol"] = rol
    for clave, valor in (extra or {}).items():
        at.session_state[clave] = valor
    at.run()
    return at


def _resumen(at):
    return {"excepciones": [str(e.value)[:300] for e in at.exception], "errores": [str(e.value)[:200] for e in at.error],
            "avisos": [str(w.value)[:120] for w in at.warning], "exitos": [str(s.value)[:120] for s in at.success],
            "botones": [b.label for b in at.button]}


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    for nombre in ("raiz", "warehouse", "volumen", "endpoint", "job_publicar", "job_vigilancia", "repo"):
        ap.add_argument("--" + nombre, required=True)
    a = ap.parse_args(argv)
    # Copia local: las importaciones desde archivos del workspace fallan dentro de los hilos de AppTest.
    import shutil
    app_dir = "/tmp/estudio_prueba_ui/app"
    shutil.rmtree("/tmp/estudio_prueba_ui", ignore_errors=True)
    shutil.copytree(os.path.join(a.raiz, "app"), app_dir)
    # Mismo formato que inyecta la plataforma para el recurso Volume de la app: /Volumes/catalogo/esquema/volumen.
    volumen_como_app = "/Volumes/" + a.volumen.replace(".", "/")
    os.environ.update({"DATABRICKS_WAREHOUSE_ID": a.warehouse, "ESTUDIO_VOLUMEN": volumen_como_app,
                       "ESTUDIO_MODELO_ENDPOINT": a.endpoint, "ESTUDIO_JOB_PUBLICAR": a.job_publicar,
                       "ESTUDIO_JOB_VIGILANCIA": a.job_vigilancia, "ESTUDIO_GITHUB_REPO": a.repo,
                       "ESTUDIO_AMBIENTE": "dev", "ESTUDIO_ALMACEN": "sqlite",
                       "ESTUDIO_RAIZ_MOTOR": os.path.join(app_dir, "motor")})
    for ruta in (app_dir, os.path.join(app_dir, "motor", "src")):
        sys.path.insert(0, ruta)
    from streamlit.testing.v1 import AppTest

    fallas = []
    for pagina in PAGINAS:
        for rol in ("productor", "hub"):
            r = _resumen(_correr(AppTest, app_dir, pagina, rol))
            LOG.info("%s como %s: %s", pagina, rol, r)
            if r["excepciones"]:
                fallas.append((pagina, rol, r["excepciones"]))

    # Flujo: nueva version desde la vigente, enviar, aprobar como Hub, ver la entrega.
    import yaml

    import app
    from estudio_app import flujo, plantilla
    vigentes = app.vigentes()
    if vigentes:
        v = vigentes[0]
        datos = yaml.safe_load(v["yaml"])
        datos["version"] = flujo.subir_version(v["version"])
        bid = app._almacen().crear_borrador(datos["id"], datos["version"], "nueva_version", plantilla.a_yaml(datos),
                                            "equipo.cuentas", version_base=v["version"])
        at = _correr(AppTest, app_dir, "pagina_editor", "productor", {"borrador_sel": bid})
        enviar = [b for b in at.button if b.label == "Enviar a aprobacion"]
        if enviar:
            enviar[0].click().run()
        estado = app._almacen().obtener(bid)["estado"]
        LOG.info("Flujo: tras enviar, estado %s; %s", estado, _resumen(at))
        if estado != "en_revision":
            fallas.append(("flujo", "productor", ["el borrador no quedo en revision: " + estado]))
        at = _correr(AppTest, app_dir, "pagina_bandeja", "hub")
        aprobar = [b for b in at.button if b.label == "Aprobar"]
        if aprobar:
            aprobar[0].click().run()
        estado = app._almacen().obtener(bid)["estado"]
        LOG.info("Flujo: tras aprobar como Hub, estado %s; %s", estado, _resumen(at))
        if estado != "aprobado":
            fallas.append(("flujo", "hub", ["el borrador no quedo aprobado: " + estado]))
        r = _resumen(_correr(AppTest, app_dir, "pagina_entrega", "productor"))
        LOG.info("Flujo: entrega %s", r)
        if "Crear pull request" not in r["botones"]:
            fallas.append(("flujo", "entrega", ["no se ofrece Crear pull request"]))
    if fallas:
        for f in fallas:
            LOG.error("FALLA %s", f)
        raise SystemExit("Prueba de interfaz con " + str(len(fallas)) + " falla(s)")
    LOG.info("Prueba de interfaz sin fallas")


if __name__ == "__main__":
    main()
