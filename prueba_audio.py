#!/usr/bin/env python3
"""Prueba de los canales de audio con un pactl de mentira: cada app tiene que caer en su canal y mover solo la suya.
QT_QPA_PLATFORM=offscreen python3 prueba_audio.py"""
import json
import os
import subprocess
import sys
import tempfile
import time

T = tempfile.mkdtemp(prefix="barra-audio-")
with open(f"{T}/pactl", "w") as f:
    f.write(f'#!/bin/sh\nif [ "$1" = "-f" ]; then cat {T}/lista.json; else echo "$@" >> {T}/ordenes; fi\n')
os.chmod(f"{T}/pactl", 0o755)
os.environ["PATH"] = T + ":" + os.environ["PATH"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import barra  # noqa: E402
from PyQt6.QtWidgets import QApplication, QSlider  # noqa: E402

fallas, abiertos = [], []


def ver(que, sale, debe):
    print("bien" if sale == debe else "MAL ", que, "" if sale == debe else f"→ {sale}, debía ser {debe}")
    if sale != debe:
        fallas.append(que)


def proceso(*args, **entorno):
    """Un programa de verdad con esa orden, para leerla en /proc."""
    p = subprocess.Popen(["python3", "-c", "import time; time.sleep(120)", *args], env={**os.environ, **entorno})
    abiertos.append(p); return p.pid


def suena(idx, nombre, programa, vol=100, pid=None, parado=False, rol=None):
    pr = {"application.name": nombre, "application.process.binary": programa}
    if pid: pr["application.process.id"] = str(pid)
    if rol: pr["media.role"] = rol
    return {"index": idx, "corked": parado, "volume": {"front-left": {"value_percent": f"{vol}%"}}, "properties": pr}


def lista(*x):
    with open(f"{T}/lista.json", "w") as f:
        json.dump(x, f)
    return barra.apps_sonando()


casa = os.path.expanduser("~")
electron = proceso("/usr/share/discord/resources/app.asar", f"--user-data-dir={casa}/.config/discord")
otra = proceso("/usr/lib/element/app.asar", f"--user-data-dir={casa}/.config/Element")
steam = proceso(SteamAppId="730")
time.sleep(.3)
ver("Discord en llamada (WEBRTC VoiceEngine)", lista(suena(1, "WEBRTC VoiceEngine", "Discord", 40)), {"Discord": [(1, 40)]})
ver("Discord que se llama Chromium", lista(suena(1, "Chromium", "Discord")), {"Discord": [(1, 100)]})
ver("Discord con el Electron del sistema", lista(suena(1, "WEBRTC VoiceEngine", "electron37", 70, electron)), {"Discord": [(1, 70)]})
ver("Discord Canary", lista(suena(1, "WEBRTC VoiceEngine", "DiscordCanary")), {"Discord": [(1, 100)]})
ver("Vesktop", lista(suena(1, "Chromium", "vesktop.bin")), {"Discord": [(1, 100)]})
ver("otra app de Electron no es el juego", lista(suena(1, "Chromium", "electron37", 100, otra)), {})
ver("voz y avisos de Discord, con un juego", lista(suena(1, "WEBRTC VoiceEngine", "Discord", 50), suena(2, "Chromium", "Discord", 80, parado=True),
    suena(3, "ELDEN RING", "wine64-preloader", 90)), {"Discord": [(1, 50), (2, 80)], "Juego": [(3, 90)]})
ver("lo que está sonando manda sobre lo pausado", lista(suena(1, "Chromium", "Discord", 10, parado=True), suena(2, "Discord", "Discord", 60)),
    {"Discord": [(2, 60), (1, 10)]})
ver("YouTube en el navegador va con Música", lista(suena(1, "Firefox", "cenit"), suena(2, "Firefox", "firefox"), suena(3, "Chromium", "chromium")),
    {"Música": [(1, 100), (2, 100), (3, 100)]})
ver("Spotify", lista(suena(1, "spotify", "spotify", 30)), {"Música": [(1, 30)]})
ver("sonidos del sistema y Steam no son el juego", lista(suena(1, "Plasma", "plasmashell"), suena(2, "Steam", "steam"), suena(3, "x", "algo", rol="event")), {})
ver("juego de Steam aunque otro suene antes", lista(suena(1, "mpv", "mpv"), suena(2, "SDL Application", "cs2", 77, steam), suena(3, "SDL Application", "cs2", 77, steam)),
    {"Juego": [(2, 77), (3, 77)]})
ver("juego llamado como un navegador", lista(suena(1, "Opera Omnia", "opera-omnia.x86_64")), {"Juego": [(1, 100)]})
ver("nada sonando", lista(), {})

# en la barra de verdad: mover «Juego» no puede tocar a Discord
app = QApplication([])
lista(suena(5, "WEBRTC VoiceEngine", "Discord", 60), suena(6, "Chromium", "Discord", 60), suena(7, "Juego", "juego", 80))


class Num:
    def setText(self, x): self.t = x


class Mentira:
    canales = {k: {"slider": QSlider(), "num": Num(), "ids": []} for k in ("Juego", "Discord", "Música")}


for k in Mentira.canales.values():
    k["slider"].setRange(0, 100)
v = Mentira(); barra.Barra.actualizar_audio(v)
ver("lo que muestra", {k: c["num"].t for k, c in v.canales.items()}, {"Juego": "80", "Discord": "60", "Música": "—"})
for canal, valor in (("Juego", 0), ("Discord", 35), ("Música", 10)):
    v.canales[canal]["slider"].setValue(valor); barra.Barra.aplicar_volumen(v, canal)
time.sleep(.5)
ver("lo que cambia", sorted(open(f"{T}/ordenes").read().split("\n")[:-1]),
    ["set-sink-input-volume 5 35%", "set-sink-input-volume 6 35%", "set-sink-input-volume 7 0%"])
for p in abiertos: p.terminate()
print("todo bien" if not fallas else f"{len(fallas)} fallas"); sys.exit(bool(fallas))
