#!/usr/bin/env bash
# Copia el motor de contratos (src, politicas, vendor, config) dentro de app/motor para que la app y los jobs
# usen exactamente las mismas reglas que el control del CI. app/motor no va al repositorio (se genera).
set -euo pipefail
AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/.." && pwd)"
DESTINO="$AQUI/app/motor"
rm -rf "$DESTINO"
mkdir -p "$DESTINO"
cp -R "$RAIZ/src" "$RAIZ/politicas" "$RAIZ/vendor" "$RAIZ/config" "$DESTINO/"
find "$DESTINO" -name "__pycache__" -type d -prune -exec rm -rf {} +
echo "motor copiado en app/motor ($(find "$DESTINO" -type f | wc -l | tr -d ' ') archivos)"
