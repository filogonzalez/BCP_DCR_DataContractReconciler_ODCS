#!/usr/bin/env bash
# Ejecuta un comando, muestra su salida con los enlaces, el id del espacio de trabajo y las IP ocultos, y devuelve su codigo.
# Los logs de un repositorio publico son publicos: GitHub solo oculta los valores de los secretos.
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
sed -E -e 's#https?://[^[:space:]"]+#<enlace omitido>#g' \
  -e 's#([Ww]orkspace(_id)?[:= ]+)[0-9]{6,}#\1<id omitido>#g' \
  -e 's#([?&]o=)[0-9]{6,}#\1<id omitido>#g' \
  -e 's#(^|[^0-9.])([0-9]{1,3}\.){3}[0-9]{1,3}([^0-9.]|$)#\1<ip omitida>\3#g' "$registro"
rm -f "$registro"
if [ "$codigo" -eq 0 ]; then
  echo "$etiqueta: correcto"
else
  echo "$etiqueta: fallo con codigo $codigo" >&2
fi
exit "$codigo"
