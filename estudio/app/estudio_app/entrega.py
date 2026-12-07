"""Entrega al CI/CD de BCP: el Estudio abre el pull request por el productor y luego lee el resultado del CI.

No cambia el CI/CD: crea una rama, sube el contrato aprobado y abre el PR como lo haria una persona. El token vive
en el secret scope de la app y se lee en tiempo de ejecucion; nunca pasa por variables de entorno ni por el codigo.
El repositorio de la demo es publico: el cuerpo del PR no lleva correos, hosts ni enlaces al workspace."""

import base64

import requests

API = "https://api.github.com"


class ErrorEntrega(RuntimeError):
    pass


def token_desde_secreto(cliente, scope, clave):
    valor = cliente.secrets.get_secret(scope=scope, key=clave).value
    return base64.b64decode(valor).decode("utf-8").strip()


def nombre_rama(contrato_id, version, borrador_id):
    return "estudio/" + contrato_id + "-v" + str(version).replace(".", "-") + "-" + borrador_id[:6]


def ruta_contrato(contrato_id):
    return "contratos/" + contrato_id + ".odcs.yaml"


def cuerpo_pr(borrador, revision, decisiones, etiqueta_rol):
    """Markdown del PR: lo aprobado, quien lo aprobo y que encontro la revision previa."""
    lineas = ["Contrato **" + borrador["contrato_id"] + " v" + borrador["version"] + "**, escrito y aprobado en el "
              "Estudio de contratos.", "", "### Aprobaciones"]
    for d in decisiones:
        if d["decision"] == "aprobado":
            lineas.append("- " + etiqueta_rol.get(d["rol"], d["rol"]) + ": " + str(d.get("persona") or "")
                          + (" (modo demo)" if d.get("modo_demo") else "")
                          + (". " + str(d["comentario"]) if d.get("comentario") else ""))
    lineas += ["", "### Revision previa en el Estudio",
               "- Resultado: " + str(revision.get("resultado")) + ", nivel " + str(revision.get("nivel")),
               "- Ruta de aprobacion: " + ", ".join(etiqueta_rol.get(r, r) for r in revision.get("ruta") or [])]
    for d in (revision.get("diferencias") or [])[:12]:
        lineas.append("- " + str(d))
    lineas += ["", "El CI/CD de siempre corre sobre este PR sin cambios. Borrador " + borrador["borrador_id"] + "."]
    return "\n".join(lineas)


class GitHub:
    def __init__(self, repo, token, sesion=None, api=API):
        if not repo or "/" not in repo:
            raise ErrorEntrega("Falta el repositorio de GitHub (ESTUDIO_GITHUB_REPO)")
        self.repo, self.token, self.api = repo, token, api.rstrip("/")
        self.http = sesion or requests.Session()

    def _h(self):
        return {"Authorization": "Bearer " + self.token, "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28"}

    def _url(self, ruta):
        return self.api + "/repos/" + self.repo + ruta

    def _pedir(self, metodo, ruta, permitir=(), **kw):
        r = self.http.request(metodo, self._url(ruta), headers=self._h(), timeout=30, **kw)
        if r.status_code >= 400 and r.status_code not in permitir:
            raise ErrorEntrega("GitHub respondio " + str(r.status_code) + " en " + ruta + ": " + r.text[:200])
        return r

    def crear_pr(self, ruta_archivo, contenido, rama, titulo, cuerpo, mensaje, base="main"):
        sha_base = self._pedir("GET", "/git/ref/heads/" + base).json()["object"]["sha"]
        self._pedir("POST", "/git/refs", permitir=(422,), json={"ref": "refs/heads/" + rama, "sha": sha_base})
        actual = self._pedir("GET", "/contents/" + ruta_archivo, permitir=(404,), params={"ref": rama})
        datos = {"message": mensaje, "branch": rama,
                 "content": base64.b64encode(contenido.encode("utf-8")).decode("ascii")}
        if actual.status_code == 200:
            datos["sha"] = actual.json()["sha"]
        self._pedir("PUT", "/contents/" + ruta_archivo, json=datos)
        existente = self._pedir("GET", "/pulls", params={"head": self.repo.split("/")[0] + ":" + rama, "state": "open"})
        if existente.json():
            pr = existente.json()[0]
        else:
            pr = self._pedir("POST", "/pulls", json={"title": titulo, "head": rama, "base": base, "body": cuerpo}).json()
        return {"numero": pr["number"], "url": pr["html_url"], "rama": rama}

    def estado(self, numero):
        pr = self._pedir("GET", "/pulls/" + str(numero)).json()
        sha = pr["head"]["sha"]
        checks = self._pedir("GET", "/commits/" + sha + "/check-runs", permitir=(403, 404)).json()
        estados = self._pedir("GET", "/commits/" + sha + "/status", permitir=(403, 404)).json()
        return {
            "estado": "integrado" if pr.get("merged") else pr.get("state"),
            "sha": sha, "merge_sha": pr.get("merge_commit_sha"),
            "checks": [{"nombre": c.get("name"), "estado": c.get("status"), "conclusion": c.get("conclusion")}
                       for c in (checks or {}).get("check_runs", [])],
            "estados": [{"nombre": s.get("context"), "estado": s.get("state"), "detalle": s.get("description")}
                        for s in (estados or {}).get("statuses", [])],
        }
