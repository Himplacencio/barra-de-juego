#!/bin/sh
set -eu

origen=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
datos="$HOME/.local/share/barra-de-juego"
bin="$HOME/.local/bin"
unidades="$HOME/.config/systemd/user"

mkdir -p "$datos" "$bin" "$unidades"
install -m 644 "$origen/../barra.py" "$datos/barra.py"
temporal=$(mktemp "$bin/.barra-de-juego.XXXXXX")
trap 'rm -f -- "$temporal"' EXIT
python3 - "$origen/barra-de-juego" "$datos/barra.py" > "$temporal" <<'PY'
from pathlib import Path
from shlex import quote
from sys import argv

lineas = Path(argv[1]).read_text().splitlines()
print("\n".join(f"ruta={quote(argv[2])}" if linea.startswith("ruta=") else linea for linea in lineas))
PY
chmod 755 "$temporal"
mv -f -- "$temporal" "$bin/barra-de-juego"
install -m 644 "$origen/barra-clips.service" "$unidades/barra-clips.service"
if ! systemctl --user daemon-reload; then
    printf '%s\n' 'No se pudo recargar systemd. Ejecuta systemctl --user daemon-reload desde tu sesión.' >&2
fi
printf '\n%s\n\n' 'Pega estas entradas en las secciones correspondientes de wayfire.ini:'
cat "$origen/wayfire.ini.ejemplo"
