#!/usr/bin/env bash
# Configura la autenticacion de Databricks para el job actual.
# AUTH_MODO=oidc: federacion OIDC de GitHub (requiere permissions id-token: write).
# AUTH_MODO=secreto: secreto del cliente de servicio (DATABRICKS_CLIENT_SECRET).
# Nunca imprime secretos ni el host del espacio de trabajo.
set -euo pipefail

faltan=()
[ -n "${DATABRICKS_HOST:-}" ] || faltan+=("DATABRICKS_HOST (secreto)")
[ -n "${DATABRICKS_CLIENT_ID:-}" ] || faltan+=("DATABRICKS_CLIENT_ID (variable)")
if [ "${#faltan[@]}" -gt 0 ]; then
  echo "Faltan configuraciones: ${faltan[*]}" >&2
  exit 1
fi

# Configuracion vacia: en un runner propio, el CLI y el SDK no deben leer los perfiles del usuario de la maquina.
vacio="${RUNNER_TEMP:-/tmp}/databrickscfg-ci"
: > "$vacio"
if [ -n "${GITHUB_ENV:-}" ]; then
  echo "DATABRICKS_CONFIG_FILE=$vacio" >> "$GITHUB_ENV"
  # En un runner propio (servicio sin llavero del sistema) el CLI guarda el token en archivo. HOME apunta a la
  # carpeta temporal del job, que se borra al terminar: el token no queda en la carpeta del usuario.
  if [ "${RUNNER_ENVIRONMENT:-}" = "self-hosted" ]; then
    casa="${RUNNER_TEMP:-/tmp}/casa-ci"
    mkdir -p "$casa"
    echo "HOME=$casa" >> "$GITHUB_ENV"
    echo "DATABRICKS_AUTH_STORAGE=plaintext" >> "$GITHUB_ENV"
  fi
fi

case "${AUTH_MODO:-}" in
  oidc)
    echo "DATABRICKS_AUTH_TYPE=github-oidc" >> "$GITHUB_ENV"
    echo "Autenticacion: federacion OIDC de GitHub."
    ;;
  secreto)
    if [ -z "${DATABRICKS_CLIENT_SECRET:-}" ]; then
      echo "Falta el secreto DATABRICKS_CLIENT_SECRET." >&2
      exit 1
    fi
    echo "DATABRICKS_CLIENT_SECRET=${DATABRICKS_CLIENT_SECRET}" >> "$GITHUB_ENV"
    echo "Autenticacion: secreto de cliente."
    ;;
  *)
    echo "La variable AUTH_MODO debe ser oidc o secreto." >&2
    exit 1
    ;;
esac
