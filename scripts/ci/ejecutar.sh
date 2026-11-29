#!/usr/bin/env bash
# Ejecuta un comando, muestra su salida con los enlaces ocultos y devuelve su codigo.
# Uso: bash ejecutar.sh "ETIQUETA" COMANDO [ARGUMENTOS...]
set -uo pipefail

if [ "$#" -lt 2 ]; then
  echo "Uso: ejecutar.sh ETIQUETA COMANDO [ARGUMENTOS...]" >&2
  exit 2
fi
etiqueta="$1"
shift
registro="$(mktemp)"
"$@" >"$registro" 2>&1
codigo=$?
sed -E 's#https?://[^[:space:]"]+#<enlace omitido>#g' "$registro"
rm -f "$registro"
if [ "$codigo" -eq 0 ]; then
  echo "$etiqueta: correcto"
else
  echo "$etiqueta: fallo con codigo $codigo" >&2
fi
exit "$codigo"
