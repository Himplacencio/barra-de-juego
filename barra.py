#!/usr/bin/env python3
"""Barra de juego (MoonOS y Quantum Linux) · diseño v3 de Quantum.

Se abre con Super + G encima del juego: oscurece la pantalla y muestra
  - Rendimiento: FPS (MangoHud), procesador, tarjeta gráfica, memoria y temperaturas
  - Capturas: últimos 30 s, captura de pantalla y grabar (gpu-screen-recorder) + últimas capturas
  - Audio: volumen del juego, Discord, música y micrófono (PipeWire)
Esc o Super + G la cierran. Alt + M silencia el micrófono.

Queda abierta en segundo plano y Super + G solo la muestra u oculta (abre al tiro):
  barra.py --fondo    arranca escondida (para el inicio de sesión)
  barra.py            muestra u oculta la barra (si no estaba abierta, la abre)
En Wayland con wlroots (Wayfire, Sway…) usa layer-shell con LayerShellQt si está disponible.

Pruebas: BARRA_PRUEBA=1 usa datos de ejemplo; BARRA_FOTO=archivo.png guarda una captura y sale;
BARRA_FONDO=imagen pone una imagen detrás (para las fotos).
Licencia: GPL-3.0 (ver LICENSE). Íconos: Lucide (ISC).
"""
import ctypes
import json
import math
import os
import queue
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import (QByteArray, QEasingCurve, QObject, QPoint, QPointF, QPropertyAnimation, QRectF,
                          QSequentialAnimationGroup, QSize, Qt, QTimer, QVariantAnimation, pyqtSignal)
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (QApplication, QFrame, QGraphicsBlurEffect, QGraphicsOpacityEffect, QHBoxLayout,
                             QLabel, QPushButton, QSlider, QVBoxLayout, QWidget)

PRUEBA = os.environ.get("BARRA_PRUEBA") == "1"
SIN_ANIMACION = os.environ.get("BARRA_SIN_ANIMACION") == "1"
HOME = Path.home()
CARPETA_CLIPS = HOME / "Videos" / "Clips"
CARPETA_CAPTURAS = HOME / "Imágenes" / "Capturas"
SERVICIO = "barra-clips.service"
MIC = "@DEFAULT_AUDIO_SOURCE@"
SALIDA = QEasingCurve.Type.OutCubic
ENTRADA = QEasingCurve.Type.InCubic

# ---------------------------------------------------------------- diseño v3 (colores de Quantum)
C = {
    "night": "#0c0b12", "panel": "#16151f", "panel2": "#1f1d2b", "panel3": "#292638", "line": "#2c2a3a",
    "fg": "#f1f0f7", "fg2": "#d8d5e6", "muted": "#aaa6bd",
    "acc": "#c3b1ff", "acc_ink": "#1a1530", "acc_soft": "rgba(195,177,255,36)",
    "cele": "#a6dcff", "rosa": "#ffb3c6", "rosa_soft": "rgba(255,179,198,41)",
}
DISPLAY = "'Manrope', 'Inter', sans-serif"
MONO = "'JetBrains Mono', 'DejaVu Sans Mono', monospace"
ESTILO = f"""
* {{ font-family: 'Inter', 'Noto Sans', sans-serif; color: {C['fg']}; }}
QFrame#pastilla {{ background: {C['panel']}; border-radius: 22px; }}
QFrame#tarjeta {{ background: {C['panel']}; border-radius: 28px; }}
QLabel#marca {{ font-family: {DISPLAY}; font-size: 20px; font-weight: 700; }}
QLabel#juego {{ font-size: 15px; color: {C['muted']}; }}
QLabel#titulo {{ font-family: {DISPLAY}; font-size: 22px; font-weight: 700; }}
QLabel#etiqueta {{ font-size: 17.5px; font-weight: 600; color: {C['fg2']}; }}
QLabel#canal {{ font-size: 17.5px; font-weight: 600; }}
QLabel#cifra {{ font-family: {MONO}; font-size: 17px; font-weight: 500; }}
QLabel#cifra2 {{ font-family: {MONO}; font-size: 17px; font-weight: 500; color: {C['muted']}; }}
QLabel#hora {{ font-family: {MONO}; font-size: 17px; font-weight: 500; color: {C['fg2']}; padding: 0 10px; }}
QLabel#fps {{ font-family: {DISPLAY}; font-size: 86px; font-weight: 800; }}
QLabel#fpsu {{ font-size: 19px; font-weight: 600; color: {C['muted']}; padding-bottom: 12px; }}
QLabel#grabando {{ font-size: 16px; font-weight: 500; color: {C['fg2']}; }}
QLabel#ayuda {{ font-family: {MONO}; font-size: 17px; font-weight: 500; color: {C['fg2']}; }}
QPushButton#pestana {{ background: transparent; border: 0; border-radius: 15px; height: 46px; padding: 0 18px;
                       font-size: 17.5px; font-weight: 600; color: {C['muted']}; }}
QPushButton#pestana[tinta="true"] {{ color: {C['acc_ink']}; }}
QPushButton#pestana[silencio="true"] {{ background: {C['rosa_soft']}; color: {C['rosa']}; }}
QPushButton#interruptor {{ text-align: left; background: transparent; border: 0; padding: 0;
                          font-size: 16px; font-weight: 500; color: {C['fg2']}; }}
QPushButton#icb, QPushButton#pin {{ background: transparent; border: 0; border-radius: 15px; }}
QPushButton#pin {{ border-radius: 12px; }}
QPushButton#pin:checked {{ background: {C['acc_soft']}; }}
QPushButton#icb:hover, QPushButton#pin:hover {{ background: {C['panel2']}; }}
QPushButton#carpeta {{ background: {C['panel2']}; border: 0; border-radius: 15px; height: 48px; padding: 0 16px;
                       font-size: 16px; font-weight: 600; }}
QSlider::groove:horizontal {{ height: 8px; background: {C['panel3']}; border-radius: 4px; }}
QSlider::sub-page:horizontal {{ background: {C['acc']}; border-radius: 4px; }}
QSlider::handle:horizontal {{ background: {C['fg']}; width: 20px; height: 20px; margin: -6px 0; border-radius: 10px; }}
"""

# ---------------------------------------------------------------- íconos (Lucide, trazo de 2 px)
I = {
    "gauge": '<path d="M12 14l4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
    "cam": '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/>',
    "vol": '<path d="M11 5 6 9H2v6h4l5 4V5Z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/>',
    "moon": '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    "pin": '<path d="M12 17v5"/><path d="M9 10.76a2 2 0 0 1-1.11 1.79l-1.78.9A2 2 0 0 0 5 15.24V16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-.76a2 2 0 0 0-1.11-1.79l-1.78-.9A2 2 0 0 1 15 10.76V7a1 1 0 0 1 1-1 2 2 0 0 0 0-4H8a2 2 0 0 0 0 4 1 1 0 0 1 1 1z"/>',
    "rew": '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
    "dot": '<circle cx="12" cy="12" r="6"/>',
    "img": '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.09-3.09a2 2 0 0 0-2.82 0L6 21"/>',
    "game": '<line x1="6" x2="10" y1="12" y2="12"/><line x1="8" x2="8" y1="10" y2="14"/><circle cx="15" cy="13" r="1"/><circle cx="18" cy="11" r="1"/><rect width="20" height="12" x="2" y="6" rx="4"/>',
    "chat": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
    "music": '<path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/>',
    "mic": '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M19 10v1a7 7 0 0 1-14 0v-1"/><path d="M12 18v4"/>',
    "micoff": '<path d="M2 2l20 20"/><path d="M18.89 13.23A7 7 0 0 0 19 12v-1"/><path d="M5 10v1a7 7 0 0 0 12 5"/><path d="M15 9.34V5a3 3 0 0 0-5.68-1.33"/><path d="M9 9v3a3 3 0 0 0 5.12 2.12"/><path d="M12 19v3"/>',
    "folder": '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
    "gear": '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
}


def pixmap(nombre, color, tam):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{I[nombre]}</svg>')
    px = QPixmap(QSize(tam, tam) * 2); px.fill(Qt.GlobalColor.transparent); px.setDevicePixelRatio(2)
    p = QPainter(px); QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0, 0, tam, tam)); p.end()
    return px


def icono(nombre, color, tam=22):
    return QIcon(pixmap(nombre, color, tam))


class Cuadro(QLabel):
    """Ícono dentro de un cuadrado redondeado (logo, botones grandes, canales de audio)."""

    def __init__(self, nombre, tam, radio, fondo, color, tam_icono):
        super().__init__()
        self.setFixedSize(tam, tam); self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.radio, self.tam_icono = radio, tam_icono
        self.poner(nombre, fondo, color)

    def poner(self, nombre, fondo, color):
        self.setPixmap(pixmap(nombre, color, self.tam_icono))
        self.setStyleSheet(f"background: {fondo}; border-radius: {self.radio}px;")


# ---------------------------------------------------------------- programas externos
def correr(args):
    """Lanza un programa sin esperar. Si no está instalado, no pasa nada (la barra no se cierra)."""
    if PRUEBA:
        return None
    try:
        return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return None


def systemctl(*args):
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None


def clips_activos():
    estado = systemctl("is-active", SERVICIO)
    return estado is not None and estado.returncode == 0


def guardar_clip():
    if not clips_activos():
        return "Activa “Guardar los últimos 30 s” primero"
    envio = systemctl("kill", "--kill-whom=main", "-s", "SIGUSR1", SERVICIO)
    if envio is not None and envio.returncode == 0:
        return "Clip guardado · Videos/Clips"
    return "No se pudo guardar el clip"


def comando_captura(solo_grim=False):
    if shutil.which("grim"):
        cmd = ["grim"]
    elif not solo_grim and shutil.which("spectacle"):
        cmd = ["spectacle", "-b", "-n", "-f", "-o"]
    else:
        return None
    CARPETA_CAPTURAS.mkdir(parents=True, exist_ok=True)
    return cmd + [str(CARPETA_CAPTURAS / time.strftime("Captura %Y-%m-%d %H-%M-%S.png"))]


def cambiar_microfono(valor="toggle"):
    try:
        return subprocess.run(["wpctl", "set-mute", MIC, valor], capture_output=True, timeout=3).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---------------------------------------------------------------- datos del PC
def leer(f):
    try:
        return Path(f).read_text()
    except OSError:
        return ""


class Medidor(QObject):
    """Lee el uso de CPU, GPU, memoria y temperaturas (sin programas extra).
    La tarjeta gráfica se lee en otro hilo (nvidia-smi puede tardar) y solo mientras la barra se ve."""

    estado_clips = pyqtSignal(bool, bool)
    estado_mic = pyqtSignal(int, bool)
    aviso = pyqtSignal(str)

    def __init__(self, padre):
        super().__init__(padre)
        self.cpu_antes = self._cpu_tiempos()
        self.gpu_ultimo = (None, None)
        self.visible = False
        self.tareas = queue.Queue()
        self.clips_prueba = True
        threading.Thread(target=self._hilo_lento, daemon=True).start()

    def visibilidad(self, visible):
        self.visible = visible
        self.tareas.put(("estado", None) if visible else ("pausa", None))

    def _hilo_lento(self):
        proxima_gpu = 0
        while True:
            espera = max(0, proxima_gpu - time.monotonic()) if self.visible and not PRUEBA else None
            try:
                tarea, valor = self.tareas.get(timeout=espera)
            except queue.Empty:
                if self.visible:
                    self.gpu_ultimo = self.gpu()
                    proxima_gpu = time.monotonic() + 1
                continue
            if tarea == "clip":
                mensaje = ("Clip guardado · Videos/Clips" if self.clips_prueba else
                           "Activa “Guardar los últimos 30 s” primero") if PRUEBA else guardar_clip()
                self.aviso.emit(mensaje)
            elif tarea in ("estado", "cambiar"):
                self._leer_clips(tarea == "cambiar", valor)
            elif tarea == "mic":
                if not cambiar_microfono(valor):
                    self.aviso.emit("No se pudo cambiar el micrófono")
                self.estado_mic.emit(*microfono())

    def _leer_clips(self, cambiar, activar):
        if PRUEBA:
            if cambiar:
                self.clips_prueba = activar
            self.estado_clips.emit(self.clips_prueba, True)
            return
        disponible = shutil.which("systemctl") is not None
        if cambiar and disponible:
            if activar and os.environ.get("WAYLAND_DISPLAY"):
                systemctl("import-environment", "WAYLAND_DISPLAY")
            resultado = systemctl("enable" if activar else "disable", "--now", SERVICIO)
            if resultado is None or resultado.returncode != 0:
                self.aviso.emit("No se pudo cambiar el servicio de clips")
        self.estado_clips.emit(disponible and clips_activos(), disponible)

    @staticmethod
    def _cpu_tiempos():
        p = leer("/proc/stat").split("\n")[0].split()[1:]
        v = [int(x) for x in p] if p else [0] * 8
        return sum(v), v[3] + (v[4] if len(v) > 4 else 0)

    def cpu(self):
        total, ocio = self._cpu_tiempos()
        t0, o0 = self.cpu_antes
        self.cpu_antes = (total, ocio)
        return 0 if total == t0 else round(100 * (1 - (ocio - o0) / (total - t0)))

    @staticmethod
    def memoria():
        m = dict(re.findall(r"(\w+):\s+(\d+)", leer("/proc/meminfo")))
        total, libre = int(m.get("MemTotal", 1)), int(m.get("MemAvailable", 0))
        return (total - libre) / 1048576, total / 1048576

    @staticmethod
    def temperatura(nombres):
        for d in Path("/sys/class/hwmon").glob("hwmon*"):
            if leer(d / "name").strip() in nombres:
                for f in sorted(d.glob("temp*_input")):
                    try:
                        return int(leer(f)) / 1000
                    except ValueError:
                        pass
        return None

    def gpu(self):
        """(uso %, temperatura) de la tarjeta gráfica principal (AMD o NVIDIA)."""
        for f in Path("/sys/class/drm").glob("card*/device/gpu_busy_percent"):   # AMD
            try:
                return int(leer(f)), self.temperatura({"amdgpu"})
            except ValueError:
                pass
        if shutil.which("nvidia-smi"):
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,temperature.gpu",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=2).stdout
                u, t = [int(x) for x in out.split("\n")[0].split(",")]
                return u, t
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        return None, None


# ---------------------------------------------------------------- audio (PipeWire)
APPS_AUDIO = {  # canal: palabras que identifican la app en PipeWire
    "Discord": ("discord", "discordcanary", "discordptb", "webcord", "vesktop", "legcord", "armcord", "equibop"),
    "Música": ("spotify", "rhythmbox", "elisa", "strawberry", "vlc"),
}
NAVEGADORES = {"firefox", "firefox-bin", "cenit", "chrome", "google-chrome", "chromium", "brave", "vivaldi-bin", "opera", "librewolf",
               "zen-bin", "msedge"}   # van con «Música»: es donde se escucha YouTube
# Programas que suenan pero nunca son el juego: sonidos del sistema, voces, el propio Steam y apps hechas con Electron
NO_JUEGO = {"plasmashell", "kwin_wayland", "kded", "speech-dispatcher", "pw-play", "pw-cat", "paplay", "aplay", "canberra-gtk-play",
            "steam", "steamwebhelper", "electron", "gpu-screen-recorder"}


def orden_de(pid):
    """Con qué orden se abrió el programa (lista vacía si no se puede saber)."""
    try:
        with open(f"/proc/{int(pid)}/cmdline", "rb") as f:
            return [a for a in f.read().decode(errors="replace").split("\0") if a]
    except (OSError, TypeError, ValueError):
        return []


def canal_de(nombre, programa, orden=(), rol=""):
    """«Discord», «Música», «Juego» o None (algo que no va en ningún canal).
    No basta el nombre: en las llamadas Discord se anuncia como «WEBRTC VoiceEngine» o «Chromium», igual que otras apps."""
    casa = os.path.expanduser("~")
    pistas = [nombre, programa] + [a.split("=", 1)[-1].replace(casa, "", 1) for a in orden
                                   if a.endswith(".asar") or a.startswith("--user-data-dir=")]
    texto = " ".join(pistas).lower()
    for canal, claves in APPS_AUDIO.items():
        if any(re.search(rf"(?<![a-z]){re.escape(k)}(?![a-z])", texto) for k in claves):
            return canal
    base = re.sub(r"[\d.]+$", "", os.path.basename(programa).lower())
    if base in NAVEGADORES:
        return "Música"
    if base in NO_JUEGO or "webrtc" in nombre.lower() or rol.lower() in ("event", "notification", "a11y"):
        return None
    return "Juego"


def parece_juego(orden, pid):
    """Se abrió desde Steam o es un programa de Windows (Proton o Wine)."""
    if any(a.lower().endswith(".exe") for a in orden[:3]):
        return True
    try:
        with open(f"/proc/{int(pid)}/environ", "rb") as f:
            return b"SteamAppId=" in f.read()
    except (OSError, TypeError, ValueError):
        return False


def apps_sonando():
    """Por canal, lo que suena ahora: {"Discord": [(id, volumen 0-100), …], …}. Una app puede tener varios sonidos a la vez."""
    if PRUEBA:
        return {"Juego": [(1, 80)], "Discord": [(2, 55)], "Música": [(3, 30)]}
    try:
        datos = json.loads(subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"],
                                          capture_output=True, text=True, timeout=3).stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    canales, juegos = {}, []
    for e in sorted(datos, key=lambda e: bool(e.get("corked"))):   # primero lo que de verdad está sonando
        p = e.get("properties", {})
        pid = p.get("application.process.id"); orden = orden_de(pid)
        canal = canal_de(p.get("application.name") or "", p.get("application.process.binary") or "", orden, p.get("media.role") or "")
        vol = next(iter(e.get("volume", {}).values()), {}).get("value_percent", "100%")
        dato = (e.get("index"), int(str(vol).rstrip("%") or 100))
        if canal == "Juego":
            juegos.append((not parece_juego(orden, pid), pid or p.get("application.name"), dato))
        elif canal:
            canales.setdefault(canal, []).append(dato)
    if juegos:   # si suenan varios programas, el que parece un juego; de él, todos sus sonidos
        elegido = min(juegos, key=lambda j: j[0])[1]
        canales["Juego"] = [d for _, quien, d in juegos if quien == elegido]
    return canales


def poner_volumen(ids, valor):
    if not PRUEBA:
        for idx in ids:
            correr(["pactl", "set-sink-input-volume", str(idx), f"{valor}%"])


def microfono():
    """(volumen 0-100, silenciado) del micrófono predeterminado."""
    if PRUEBA:
        return 70, True
    try:
        out = subprocess.run(["wpctl", "get-volume", MIC], capture_output=True, text=True, timeout=2).stdout
        v = re.search(r"([\d.]+)", out)
        return round(float(v.group(1)) * 100) if v else 100, "MUTED" in out
    except (OSError, subprocess.SubprocessError):
        return 100, False


def nombre_del_juego():
    """El nombre de la ventana activa antes de abrir la barra (KDE). Si no se sabe, nada."""
    if PRUEBA:
        return "Carreras Neón"
    if shutil.which("kdotool"):
        try:
            return subprocess.run(["kdotool", "getactivewindow", "getwindowname"], capture_output=True,
                                  text=True, timeout=2).stdout.strip()[:40]
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def ultimas_capturas(n=3):
    archivos = [f for d in (CARPETA_CLIPS, CARPETA_CAPTURAS) if d.is_dir() for f in d.iterdir()
                if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")]
    return sorted(archivos, key=lambda f: f.stat().st_mtime, reverse=True)[:n]


# ---------------------------------------------------------------- piezas de la interfaz
class Pestana(QPushButton):
    def __init__(self, texto, ic, activa):
        super().__init__("\u2002" + texto)   # espacio entre ícono y texto
        self.setObjectName("pestana"); self.setCheckable(True); self.setChecked(activa)
        self.setIconSize(QSize(22, 22)); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.iconos = [icono(ic, C[k]) for k in ("muted", "acc_ink")]
        self.relleno = 0.0
        self.animacion = QVariantAnimation(self); self.animacion.valueChanged.connect(self.pintar)
        self.espera = QTimer(self); self.espera.setSingleShot(True)
        self.espera.timeout.connect(lambda: self.llenar(self.isChecked()))
        self.toggled.connect(self.llenar)
        self.pintar(float(activa))

    def pintar(self, valor):
        self.relleno = valor
        tinta = valor >= 0.5
        if self.property("tinta") != tinta:
            self.setProperty("tinta", tinta); self.setIcon(self.iconos[tinta])
            self.style().unpolish(self); self.style().polish(self)
        self.update()

    def llenar(self, activa):
        self.espera.stop(); self.animacion.stop()
        if SIN_ANIMACION:
            return self.pintar(float(activa))
        self.animacion.setStartValue(self.relleno); self.animacion.setEndValue(float(activa))
        self.animacion.setDuration(300 if activa else 160)
        self.animacion.setEasingCurve(SALIDA if activa else ENTRADA); self.animacion.start()

    def abrir(self, retraso):
        self.detener()
        self.pintar(float(self.isChecked()) if SIN_ANIMACION else 0.0)
        if self.isChecked() and not SIN_ANIMACION:
            self.espera.start(retraso)

    def detener(self):
        self.espera.stop(); self.animacion.stop()

    def paintEvent(self, e):
        if self.relleno:
            p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
            contorno = QPainterPath(); contorno.addRoundedRect(QRectF(self.rect()), 15, 15)
            alto = self.height() * self.relleno
            p.setClipRect(QRectF(0, self.height() - alto, self.width(), alto))
            p.fillPath(contorno, QColor(C["acc"])); p.end()
        super().paintEvent(e)


class Rodillo(QLabel):
    def __init__(self):
        super().__init__("—")
        self.setObjectName("fps")
        self.actual = self.anterior = self.ultimo = None
        self.contando = False
        self.progreso = 1.0
        self.animacion = QVariantAnimation(self); self.animacion.setEasingCurve(SALIDA)
        self.animacion.setStartValue(0.0); self.animacion.setEndValue(1.0)
        self.animacion.valueChanged.connect(self.avanzar); self.animacion.finished.connect(self.terminar)
        self.espera = QTimer(self); self.espera.setSingleShot(True)
        self.espera.timeout.connect(lambda: self.animacion.start())

    def avanzar(self, progreso):
        self.progreso = progreso
        self.update()

    def poner(self, fps):
        self.ultimo = fps
        if self.contando or fps == self.actual:
            return
        self.animacion.stop()
        self.anterior, self.actual = self.actual, fps
        self.setText(str(fps) if fps is not None else "—")
        if SIN_ANIMACION or fps is None or self.anterior is None:
            self.setMinimumWidth(0)
            self.avanzar(1.0)
        else:
            columnas = max(len(str(self.anterior)), len(str(fps)))
            self.setMinimumWidth(columnas * self.fontMetrics().horizontalAdvance("0"))
            self.avanzar(0.0)
            self.animacion.setDuration(250); self.animacion.start()

    def abrir(self):
        self.detener()
        if SIN_ANIMACION or self.actual is None:
            return
        self.contando = True
        self.avanzar(0.0)
        self.animacion.setDuration(1100); self.espera.start(400)

    def terminar(self):
        self.contando = False
        self.setMinimumWidth(0)
        self.poner(self.ultimo)

    def detener(self):
        self.espera.stop(); self.animacion.stop()
        self.contando = False
        self.setMinimumWidth(0)
        self.avanzar(1.0)

    def paintEvent(self, e):
        if self.progreso == 1.0 or self.actual is None:
            return super().paintEvent(e)
        p = QPainter(self); p.setFont(self.font()); p.setPen(QColor(C["fg"]))
        ancho, alto = self.fontMetrics().horizontalAdvance("0"), self.height()
        n = len(str(self.actual)) if self.contando else max(len(str(self.actual)), len(str(self.anterior)))
        antes = str(self.anterior).rjust(n)
        sentido = 1 if not self.contando and self.actual < self.anterior else -1
        for i, nuevo in enumerate(str(self.actual).rjust(n)):
            if self.contando:
                unidad = 10 ** (n - i - 1)
                valor = self.actual * self.progreso
                digito, resto = divmod(valor, unidad)
                viejo, nuevo = str(int(digito) % 10), str((int(digito) + 1) % 10)
                if valor < unidad and unidad > 1:
                    viejo = " "
                avance = max(0.0, 1 - (unidad - resto))
            else:
                viejo = antes[i]
                avance = self.progreso if viejo != nuevo else 0.0
            rect = QRectF(i * ancho, sentido * alto * avance, ancho, alto)
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, viejo)
            if avance:
                p.drawText(rect.translated(0, -sentido * alto), Qt.AlignmentFlag.AlignCenter, nuevo)


class Fundido(QGraphicsBlurEffect):
    """Dibuja la tarjeta con desenfoque y opacidad en un solo efecto."""

    def __init__(self, padre, radio, opacidad):
        super().__init__(padre)
        self.setBlurRadius(radio)
        self.opacidad = opacidad

    def draw(self, pintor):
        pintor.save()
        pintor.setOpacity(pintor.opacity() * self.opacidad)
        super().draw(pintor)
        pintor.restore()

    def poner(self, radio, opacidad):
        self.opacidad = opacidad
        self.setBlurRadius(radio)
        self.update()


class Grafico(QWidget):
    """Línea con la historia de los FPS."""

    def __init__(self):
        super().__init__()
        self.valores = []
        self.setFixedHeight(56)

    def agregar(self, v):
        self.valores = (self.valores + [v])[-49:]
        self.update()

    def paintEvent(self, _):
        if len(self.valores) < 2:
            return
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lo, hi = min(self.valores) - 5, max(self.valores) + 5
        w, h = self.width(), self.height() - 4
        camino = QPainterPath()
        for i, v in enumerate(self.valores):
            pt = QPointF(i * w / (len(self.valores) - 1), 2 + h - (v - lo) / (hi - lo) * h)
            camino.lineTo(pt) if i else camino.moveTo(pt)
        pen = QPen(QColor(C["acc"]), 2.5); pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen); p.drawPath(camino)


class Pista(QWidget):
    """Barrita de 8 px que se llena (procesador, gráfica, memoria)."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(8); self.frac = 0.0; self.escala = 1.0   # escala: animación de entrada

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing); p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(C["panel3"])); p.drawRoundedRect(QRectF(self.rect()), 4, 4)
        w = self.width() * max(0.0, min(self.frac * self.escala, 1.0))
        if w > 1:
            p.setBrush(QColor(C["acc"])); p.drawRoundedRect(QRectF(0, 0, w, 8), 4, 4)


class Fila(QWidget):
    """Procesador / Gráfica / Memoria: nombre (128) · barra · valor (78) · temperatura (58)."""

    def __init__(self, nombre):
        super().__init__()
        l = QHBoxLayout(self); l.setContentsMargins(0, 12, 0, 12); l.setSpacing(14)
        e = QLabel(nombre); e.setObjectName("etiqueta"); e.setFixedWidth(128); l.addWidget(e)
        self.pista = Pista(); l.addWidget(self.pista, 1)
        self.valor = QLabel("—"); self.valor.setObjectName("cifra"); self.valor.setFixedWidth(78)
        self.temp = QLabel(""); self.temp.setObjectName("cifra2"); self.temp.setFixedWidth(58)
        for x in (self.valor, self.temp):
            x.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter); l.addWidget(x)

    def poner(self, frac, valor, temp=None):
        self.pista.frac = frac; self.pista.update()
        self.valor.setText(valor); self.temp.setText(f"{temp:.0f}°" if temp else "")

    def paintEvent(self, _):
        p = QPainter(self); p.setPen(QColor(C["line"])); p.drawLine(0, 0, self.width(), 0)


class BotonGrande(QPushButton):
    """Últimos 30 s / Captura / Grabar: ícono en cuadro de 56 px, nombre y atajo."""

    def __init__(self, ic, texto, atajo, principal=False):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor); self.setMinimumHeight(150)
        fondo = C["acc"] if principal else C["panel2"]
        tinta = C["acc_ink"] if principal else C["fg"]
        self.setStyleSheet(f"QPushButton {{ background: {fondo}; border: 0; border-radius: 22px; }}"
                           f"QPushButton:hover {{ background: {'#cfc0ff' if principal else '#262337'}; }}")
        v = QVBoxLayout(self); v.setContentsMargins(10, 18, 10, 18); v.setSpacing(8)
        self.cuadro = Cuadro(ic, 56, 17, "rgba(26,21,48,36)" if principal else C["panel3"], tinta, 26)
        v.addWidget(self.cuadro, 0, Qt.AlignmentFlag.AlignHCenter)
        t = self.texto = QLabel(texto)
        t.setStyleSheet(f"font-size: 17.5px; font-weight: 600; color: {tinta}; background: transparent;")
        self.setAccessibleName(texto)
        a = QLabel(atajo); a.setStyleSheet(f"font-family: {MONO}; font-size: 15px; font-weight: 500; background: transparent;"
                                           f"color: {'rgba(26,21,48,173)' if principal else C['muted']};")
        for x in (self.cuadro, t, a):
            x.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        for x in (t, a):
            x.setAlignment(Qt.AlignmentFlag.AlignHCenter); v.addWidget(x)


class Miniatura(QLabel):
    def __init__(self, archivo=None):
        super().__init__()
        self.setFixedSize(84, 48)
        self.archivo = archivo

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        camino = QPainterPath(); camino.addRoundedRect(QRectF(self.rect()), 10, 10); p.setClipPath(camino)
        if self.archivo:
            px = QPixmap(str(self.archivo)).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                    Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(0, 0, px)
        else:   # ejemplo: cielo, suelo y el auto del juego
            p.fillRect(0, 0, 84, 27, QColor("#4a3d6e")); p.fillRect(0, 27, 84, 21, QColor("#211b33"))
            p.setBrush(QColor("#e48aa6")); p.setPen(Qt.PenStyle.NoPen); p.drawRoundedRect(QRectF(34, 35, 16, 7), 3, 3)


def tarjeta(titulo):
    f = QFrame(); f.setObjectName("tarjeta"); f.setFixedWidth(560)
    v = QVBoxLayout(f); v.setContentsMargins(26, 26, 26, 26); v.setSpacing(0)
    h = QHBoxLayout(); h.setSpacing(12)
    t = QLabel(titulo); t.setObjectName("titulo"); h.addWidget(t, 1)
    pin = QPushButton(); pin.setObjectName("pin"); pin.setCheckable(True); pin.setFixedSize(38, 38)
    pin.setIconSize(QSize(19, 19)); pin.setToolTip("Fijar en pantalla")
    pin.toggled.connect(lambda on, b=pin: b.setIcon(icono("pin", C["acc"] if on else C["muted"], 19)))
    pin.setIcon(icono("pin", C["muted"], 19)); h.addWidget(pin)
    v.addLayout(h); v.addSpacing(18)
    f.pin = pin
    return f, v


def pastilla():
    f = QFrame(); f.setObjectName("pastilla"); f.setFixedHeight(62)
    h = QHBoxLayout(f); h.setContentsMargins(8, 8, 8, 8); h.setSpacing(6)
    return f, h


# ---------------------------------------------------------------- la barra
class Barra(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Barra de juego")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.medidor = Medidor(self)
        self.oscuro = 0.74
        self.animaciones = set()
        self.abriendo = self.cerrando = self.capa = False
        self.grabacion = None
        self.detenido = False

        # ---- barra de arriba: tres pastillas
        self.arriba = QWidget(self); fila = QHBoxLayout(self.arriba); fila.setContentsMargins(0, 0, 0, 0); fila.setSpacing(12)
        marca, h = pastilla(); h.setContentsMargins(8, 8, 20, 8); h.setSpacing(12)
        h.addWidget(Cuadro("game", 46, 14, C["acc"], C["acc_ink"], 24))
        txt = QVBoxLayout(); txt.setSpacing(0)
        b = QLabel("Barra de juego"); b.setObjectName("marca"); txt.addWidget(b)
        juego = nombre_del_juego()
        if juego:
            s = QLabel(juego); s.setObjectName("juego"); txt.addWidget(s)
        h.addLayout(txt); fila.addWidget(marca)

        pest, h = pastilla()
        self.pestanas = {}
        for clave, ic in (("Rendimiento", "gauge"), ("Capturas", "cam"), ("Audio", "vol")):
            bt = Pestana(clave, ic, True)
            bt.toggled.connect(lambda on, k=clave: self.tarjetas[k].setVisible(on))
            self.pestanas[clave] = bt; h.addWidget(bt)
        self.molestar = Pestana("No molestar", "moon", False); h.addWidget(self.molestar)
        fila.addWidget(pest)

        der, h = pastilla()
        self.mic = QPushButton("\u2002Micrófono"); self.mic.setObjectName("pestana"); self.mic.setCheckable(True)
        self.mic.setIconSize(QSize(22, 22)); self.mic.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic.toggled.connect(self.silenciar_mic); h.addWidget(self.mic)
        self.reloj = QLabel(); self.reloj.setObjectName("hora"); h.addWidget(self.reloj)
        ajustes = QPushButton(); ajustes.setObjectName("icb"); ajustes.setFixedSize(46, 46)
        ajustes.setIcon(icono("gear", C["fg2"], 23)); ajustes.setIconSize(QSize(23, 23)); ajustes.setToolTip("Ajustes")
        h.addWidget(ajustes)
        fila.addWidget(der)
        self.pastillas = [marca, pest, der]

        # ---- tarjetas
        self.tarjetas = {}
        t, v = tarjeta("Rendimiento"); t.pin.setChecked(True)
        fl = QHBoxLayout(); fl.setSpacing(10)
        self.fps = Rodillo(); fl.addWidget(self.fps, 0, Qt.AlignmentFlag.AlignBottom)
        u = QLabel("FPS"); u.setObjectName("fpsu"); fl.addWidget(u, 0, Qt.AlignmentFlag.AlignBottom); fl.addStretch(1)
        v.addLayout(fl); v.addSpacing(14)
        self.grafico = Grafico(); v.addWidget(self.grafico); v.addSpacing(16)
        self.f_cpu, self.f_gpu, self.f_ram = Fila("Procesador"), Fila("Gráfica"), Fila("Memoria")
        for f in (self.f_cpu, self.f_gpu, self.f_ram):
            v.addWidget(f)
        self.tarjetas["Rendimiento"] = t

        t, v = tarjeta("Capturas")
        g = QHBoxLayout(); g.setSpacing(12)
        for i, (ic, texto, atajo) in enumerate((("rew", "Últimos 30 s", "Super Alt G"), ("img", "Captura", "Super Alt S"),
                                                ("dot", "Grabar", "Super Alt R"))):
            bt = BotonGrande(ic, texto, atajo, principal=(i == 0))
            bt.clicked.connect(lambda _=False, k=texto: self.capturar(k)); g.addWidget(bt)
            if ic == "dot":
                self.boton_grabar = bt
        v.addLayout(g); v.addSpacing(16)
        self.interruptor = QPushButton(); self.interruptor.setObjectName("interruptor")
        self.interruptor.setCheckable(True); self.interruptor.setIconSize(QSize(10, 10))
        self.interruptor.setCursor(Qt.CursorShape.PointingHandCursor)
        self.interruptor.clicked.connect(self.cambiar_clips)
        self.punto = QVariantAnimation(self); self.punto.setDuration(1300); self.punto.setLoopCount(-1)
        self.punto.setKeyValueAt(0, 0.45); self.punto.setKeyValueAt(0.5, 1.0); self.punto.setKeyValueAt(1, 0.45)
        self.punto.valueChanged.connect(self.pintar_punto)
        self.estado_clips(PRUEBA, False)
        v.addWidget(self.interruptor); v.addSpacing(16)
        sep = QFrame(); sep.setFixedHeight(1); sep.setStyleSheet(f"background: {C['line']};"); v.addWidget(sep); v.addSpacing(16)
        rec = QHBoxLayout(); rec.setSpacing(10)
        archivos = ultimas_capturas() or ([None] * 3 if PRUEBA else [])
        for a in archivos:
            rec.addWidget(Miniatura(a))
        rec.addStretch(1)
        carpeta = QPushButton(" Abrir carpeta"); carpeta.setObjectName("carpeta"); carpeta.setIcon(icono("folder", C["acc"], 21))
        carpeta.setIconSize(QSize(21, 21)); carpeta.setCursor(Qt.CursorShape.PointingHandCursor)
        carpeta.clicked.connect(self.abrir_carpeta); rec.addWidget(carpeta)
        v.addLayout(rec)
        self.tarjetas["Capturas"] = t

        t, v = tarjeta("Audio")
        self.canales = {}
        for i, (nombre, ic) in enumerate((("Juego", "game"), ("Discord", "chat"), ("Música", "music"), ("Micrófono", "mic"))):
            h = QHBoxLayout(); h.setSpacing(14)
            cuadro = Cuadro(ic, 46, 14, C["panel3"], C["fg2"], 22); h.addWidget(cuadro)
            e = QLabel(nombre); e.setObjectName("canal"); e.setFixedWidth(108); h.addWidget(e)
            s = QSlider(Qt.Orientation.Horizontal); s.setRange(0, 100); h.addWidget(s, 1)
            n = QLabel("—"); n.setObjectName("cifra2"); n.setFixedWidth(44)
            n.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter); h.addWidget(n)
            espera = QTimer(self); espera.setSingleShot(True); espera.setInterval(80)   # no lanzar un proceso por cada píxel
            espera.timeout.connect(lambda k=nombre: self.aplicar_volumen(k))
            s.valueChanged.connect(lambda val, k=nombre: self.volumen(k, val))
            self.canales[nombre] = {"slider": s, "num": n, "cuadro": cuadro, "ids": [], "espera": espera}
            if i:
                v.addSpacing(16)
            v.addLayout(h)
        self.tarjetas["Audio"] = t
        for t in self.tarjetas.values():
            t.setParent(self)

        # ---- ayuda abajo
        self.ayuda = QWidget(self); fila_ayuda = QHBoxLayout(self.ayuda); fila_ayuda.setContentsMargins(0, 0, 0, 0)
        fila_ayuda.setSpacing(10)
        for texto, es_tecla in (("Esc", True), ("o", False), ("Super G", True), ("para cerrar", False)):
            l = QLabel(texto); l.setObjectName("ayuda")
            if es_tecla:
                l.setStyleSheet(f"background: {C['panel2']}; color: {C['fg']}; border-radius: 8px; padding: 4px 10px;")
            fila_ayuda.addWidget(l)

        self.actualizar_audio()
        self.timer = QTimer(self); self.timer.timeout.connect(self.actualizar)
        self.timer_grabacion = QTimer(self); self.timer_grabacion.setInterval(150)
        self.timer_grabacion.timeout.connect(self.ver_grabacion)
        self.medidor.estado_clips.connect(self.estado_clips); self.medidor.aviso.connect(self.avisar)
        self.medidor.estado_mic.connect(self.actualizar_mic)
        self.aviso = QLabel(self); self.aviso.setObjectName("grabando")
        self.aviso.setStyleSheet(f"background: {C['panel']}; border-radius: 12px; padding: 8px 14px;")
        self.aviso.hide()
        self.timer_aviso = QTimer(self); self.timer_aviso.setSingleShot(True)
        self.timer_aviso.timeout.connect(self.aviso.hide)

    # -------- posiciones (diseño hecho para 1920 × 1080)
    def colocar(self):
        self.arriba.adjustSize()
        self.arriba.move((self.width() - self.arriba.width()) // 2, 26)
        x = (self.width() - (3 * 560 + 2 * 20)) // 2
        for i, t in enumerate(self.tarjetas.values()):
            t.adjustSize(); t.base = QPoint(x + i * 580, 138); t.move(t.base)
        self.ayuda.adjustSize()
        self.ayuda.move((self.width() - self.ayuda.width()) // 2, self.height() - 26 - self.ayuda.height())
        self.colocar_aviso()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not (self.abriendo or self.cerrando):
            self.colocar()

    # -------- fondo oscurecido (74 % de negro)
    def paintEvent(self, _):
        p = QPainter(self)
        if os.environ.get("BARRA_FONDO"):  # solo para fotos de prueba: una imagen «del juego» detrás
            p.drawPixmap(self.rect(), QPixmap(os.environ["BARRA_FONDO"]))
        p.fillRect(self.rect(), QColor(7, 6, 12, int(255 * self.oscuro)))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.ocultar()
        elif e.key() == Qt.Key.Key_M and e.modifiers() & Qt.KeyboardModifier.AltModifier:
            self.mic.toggle()

    # -------- animaciones (tiempos de la ficha v3)
    def animar(self, objeto, prop, desde, hasta, ms, retraso=0, curva=SALIDA, al_cambiar=None):
        a = QPropertyAnimation(objeto, prop) if prop else QVariantAnimation()
        a.setStartValue(desde); a.setEndValue(hasta); a.setDuration(ms); a.setEasingCurve(curva)
        if al_cambiar:
            a.valueChanged.connect(al_cambiar)
        grupo = QSequentialAnimationGroup(self)
        if retraso:
            grupo.addPause(retraso)
        grupo.addAnimation(a)
        self.animaciones.add(grupo)
        grupo.finished.connect(lambda: (self.animaciones.discard(grupo), grupo.deleteLater()))
        grupo.start()
        return grupo

    def detener_animaciones(self):
        for a in self.animaciones:
            a.stop(); a.deleteLater()
        self.animaciones.clear()
        for p in (*self.pestanas.values(), self.molestar):
            p.detener()
        self.fps.detener()

    def limpiar_efectos(self):
        for w in (*self.pastillas, *self.tarjetas.values()):
            w.setGraphicsEffect(None)

    def poner_oscuro(self, valor):
        self.oscuro = valor; self.update()

    def abrir(self):
        self.detener_animaciones()
        self.limpiar_efectos()
        self.cerrando = False
        self.colocar()
        retraso_pestana = 350
        for p in (*self.pestanas.values(), self.molestar):
            p.abrir(retraso_pestana)
            if p.isChecked():
                retraso_pestana += 70
        self.fps.abrir()
        if SIN_ANIMACION:
            self.poner_oscuro(0.74)
            return
        self.abriendo = True
        self.poner_oscuro(0.0)
        self.animar(None, None, 0.0, 0.74, 400, al_cambiar=self.poner_oscuro)
        # barra de arriba: baja 30 px con rebote; las pastillas aparecen una tras otra
        base = self.arriba.pos()
        self.arriba.move(base - QPoint(0, 30))
        self.animar(self.arriba, b"pos", self.arriba.pos(), base, 500, 50, QEasingCurve.Type.OutBack)
        for i, p in enumerate(self.pastillas):
            ef = QGraphicsOpacityEffect(p); ef.setOpacity(0); p.setGraphicsEffect(ef)
            a = self.animar(ef, b"opacity", 0.0, 1.0, 300, 50 + 60 * i)
            a.finished.connect(lambda p=p: p.setGraphicsEffect(None))
        # tarjetas: suben 36 px, aparecen y se enfocan en cascada
        for i, t in enumerate(self.tarjetas.values()):
            retraso = 300 + 120 * i
            ef = Fundido(t, 10, 0.0); t.setGraphicsEffect(ef)
            t.move(t.base + QPoint(0, 36))
            a = self.animar(None, None, 0.0, 1.0, 550, retraso,
                            al_cambiar=lambda v, ef=ef: ef.poner(10 * (1 - v), v))
            a.finished.connect(lambda t=t: t.setGraphicsEffect(None))
            movimiento = self.animar(t, b"pos", t.pos(), t.base, 550, retraso)
        movimiento.finished.connect(self.terminar_apertura)
        # barras de CPU, GPU y memoria: crecen desde 0 con rebote
        for i, f in enumerate((self.f_cpu, self.f_gpu, self.f_ram)):
            f.pista.escala = 0.0
            self.animar(None, None, 0.0, 1.0, 900, 600 + 80 * i, QEasingCurve.Type.OutBack,
                        lambda v, pista=f.pista: (setattr(pista, "escala", v), pista.update()))

    def terminar_apertura(self):
        self.abriendo = False
        self.colocar()

    def cerrar(self):
        if self.cerrando:
            return
        if SIN_ANIMACION:
            return self.ocultar(animado=False)
        self.timer.stop()
        self.detener_animaciones()
        self.abriendo = False
        self.cerrando = True
        for i, t in enumerate(reversed(list(self.tarjetas.values()))):
            ef = t.graphicsEffect()
            if ef is None:
                ef = Fundido(t, 0, 1.0); t.setGraphicsEffect(ef)
            radio, opacidad = ef.blurRadius(), ef.opacidad
            self.animar(None, None, 0.0, 1.0, 350, 70 * i, ENTRADA,
                        lambda v, ef=ef, r=radio, o=opacidad: ef.poner(r + (8 - r) * v, o * (1 - v)))
            self.animar(t, b"pos", t.pos(), t.pos() + QPoint(0, 40), 350, 70 * i, ENTRADA)
        a = self.animar(None, None, self.oscuro, 0.0, 400, 150, ENTRADA, self.poner_oscuro)
        a.finished.connect(lambda: self.ocultar(animado=False))

    def mostrar(self):
        self.medidor.visibilidad(True); self.timer.start(600)
        self.actualizar_audio(); self.actualizar()
        self.resize(self.screen().size())
        self.abrir()
        if self.capa:
            self.show()
        else:
            self.showFullScreen(); self.raise_(); self.activateWindow()
        self.animar_punto()

    def ocultar(self, animado=True):
        if animado and self.isVisible():
            return self.cerrar()
        self.medidor.visibilidad(False); self.timer.stop()
        self.punto.stop()
        self.detener_animaciones()
        self.abriendo = self.cerrando = False
        self.hide()
        self.limpiar_efectos()
        self.timer_aviso.stop()
        self.aviso.hide()

    def alternar(self):
        self.ocultar() if self.isVisible() and not self.cerrando else self.mostrar()

    # -------- datos
    def actualizar(self):
        self.reloj.setText(time.strftime("%H:%M"))
        if PRUEBA:
            cpu, t_cpu, (gu, gt), (usada, total) = 38, 62, (71, 68), (9.2, 16)
        else:
            cpu, t_cpu = self.medidor.cpu(), self.medidor.temperatura({"k10temp", "coretemp", "zenpower"})
            (gu, gt), (usada, total) = self.medidor.gpu_ultimo, self.medidor.memoria()
        self.f_cpu.poner(cpu / 100, f"{cpu} %", t_cpu)
        self.f_gpu.poner((gu or 0) / 100, f"{gu} %" if gu is not None else "—", gt)
        self.f_ram.poner(usada / total, f"{usada:.1f} GB".replace(".", ","))
        fps = self.leer_fps()
        self.fps.poner(fps)
        if fps:
            self.grafico.agregar(fps)

    def leer_fps(self):
        """Por ahora: datos de prueba. Siguiente paso: leer los FPS que mide MangoHud."""
        if PRUEBA:
            i = len(self.grafico.valores)
            return 140 + random.randint(-4, 4) + (-16 if 30 < i < 34 else 0)
        return None

    def actualizar_audio(self):
        apps = apps_sonando()
        for nombre, c in self.canales.items():
            s = c["slider"]
            if nombre == "Micrófono":
                self.actualizar_mic(*microfono())
                continue
            suena = apps.get(nombre, [])
            c["ids"] = [idx for idx, _ in suena]
            s.blockSignals(True); s.setValue(suena[0][1] if suena else 0); s.setEnabled(bool(suena)); s.blockSignals(False)
            c["num"].setText(str(s.value()) if suena else "—")

    def volumen(self, nombre, valor):
        """El número cambia al instante; el volumen real se aplica 80 ms después de dejar de mover."""
        c = self.canales[nombre]
        if not (nombre == "Micrófono" and self.mic.isChecked()):
            c["num"].setText(str(valor))
        c["espera"].start()

    def aplicar_volumen(self, nombre):
        c = self.canales[nombre]
        valor = c["slider"].value()
        if nombre == "Micrófono":
            correr(["wpctl", "set-volume", MIC, f"{valor / 100:.2f}"])
        else:
            poner_volumen(c["ids"], valor)

    def pintar_mic(self, mudo):
        self.mic.setProperty("silencio", mudo)
        self.mic.style().unpolish(self.mic); self.mic.style().polish(self.mic)
        self.mic.setIcon(icono("micoff" if mudo else "mic", C["rosa"] if mudo else C["muted"], 22))
        c = self.canales["Micrófono"]
        c["cuadro"].poner("micoff" if mudo else "mic", C["rosa_soft"] if mudo else C["panel3"], C["rosa"] if mudo else C["fg2"])
        c["slider"].setStyleSheet("QSlider::sub-page:horizontal { background: #4a4560; }"
                                  "QSlider::handle:horizontal { background: #6a6580; }" if mudo else "")
        c["num"].setStyleSheet(f"color: {C['rosa']};" if mudo else "")
        c["num"].setText("0" if mudo else str(c["slider"].value()))

    def actualizar_mic(self, vol, mudo):
        s = self.canales["Micrófono"]["slider"]
        s.blockSignals(True); s.setValue(vol); s.blockSignals(False)
        self.mic.blockSignals(True); self.mic.setChecked(mudo); self.mic.blockSignals(False)
        self.pintar_mic(mudo)

    def silenciar_mic(self, on):
        if not PRUEBA:
            self.medidor.tareas.put(("mic", "1" if on else "0"))
        self.pintar_mic(on)

    def cambiar_clips(self, activar):
        self.interruptor.setEnabled(False)
        self.medidor.tareas.put(("cambiar", activar))

    def estado_clips(self, activo, disponible):
        self.interruptor.setChecked(activo); self.interruptor.setEnabled(disponible)
        self.interruptor.setText(" Guardando los últimos 30 s en segundo plano" if activo else
                                 " Guardar los últimos 30 s está apagado")
        self.animar_punto()

    def animar_punto(self):
        self.punto.stop()
        self.pintar_punto(1.0)
        if self.isVisible() and self.interruptor.isChecked() and not SIN_ANIMACION:
            self.punto.start()

    def pintar_punto(self, opacidad):
        px = QPixmap(20, 20); px.setDevicePixelRatio(2); px.fill(Qt.GlobalColor.transparent)
        p = QPainter(px); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(C["cele"] if self.interruptor.isChecked() else C["muted"])
        color.setAlphaF(opacidad)
        p.setBrush(color); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(0, 0, 10, 10); p.end()
        self.interruptor.setIcon(QIcon(px))

    def colocar_aviso(self):
        self.aviso.adjustSize()
        self.aviso.move((self.width() - self.aviso.width()) // 2, self.ayuda.y() - self.aviso.height() - 12)

    def avisar(self, texto):
        if not self.isVisible() or self.cerrando:
            if not correr(["notify-send", "Barra de juego", texto]):
                print(texto, file=sys.stderr)
            return
        self.aviso.setText(texto); self.colocar_aviso()
        self.aviso.show(); self.aviso.raise_(); self.timer_aviso.start(3000)

    def capturar(self, que):
        if que == "Últimos 30 s":
            self.medidor.tareas.put(("clip", None))
        elif que == "Grabar":
            self.grabar()
        elif not PRUEBA:
            try:
                cmd = comando_captura()
            except OSError:
                return self.avisar("No se pudo crear la carpeta de capturas")
            if cmd is None:
                return self.avisar("Instala grim o Spectacle para tomar capturas")
            self.ocultar(animado=False)
            QTimer.singleShot(300, lambda: correr(cmd))

    def grabar(self):
        if self.grabacion is not None:
            if not self.detenido:
                try:
                    self.grabacion.send_signal(signal.SIGINT)
                    self.detenido = True
                    self.boton_grabar.setEnabled(False)
                except OSError:
                    self.avisar("No se pudo detener la grabación")
            return
        if PRUEBA:
            return
        if not shutil.which("gpu-screen-recorder"):
            return self.avisar("Instala gpu-screen-recorder para grabar")
        try:
            CARPETA_CLIPS.mkdir(parents=True, exist_ok=True)
        except OSError:
            return self.avisar("No se pudo crear la carpeta de clips")
        destino = CARPETA_CLIPS / time.strftime("Grabacion-%Y-%m-%d-%H-%M-%S.mp4")
        self.grabacion = correr(["gpu-screen-recorder", "-w", "screen", "-f", "60", "-a", "default_output",
                                "-c", "mp4", "-o", str(destino)])
        if self.grabacion is None:
            return self.avisar("No se pudo iniciar gpu-screen-recorder")
        self.pintar_grabacion(True)
        self.timer_grabacion.start()

    def pintar_grabacion(self, activa):
        bt = self.boton_grabar
        texto = "Detener" if activa else "Grabar"
        bt.texto.setText(texto); bt.setAccessibleName(texto)
        bt.cuadro.poner("dot", C["panel3"], C["rosa"] if activa else C["fg"])

    def ver_grabacion(self):
        codigo = self.grabacion.poll()
        if codigo is None:
            return
        self.timer_grabacion.stop()
        self.grabacion = None
        self.detenido = False
        self.boton_grabar.setEnabled(True)
        self.pintar_grabacion(False)
        self.avisar("Grabación guardada · Videos/Clips" if codigo == 0 else "La grabación terminó con un error")

    def abrir_carpeta(self):
        CARPETA_CLIPS.mkdir(parents=True, exist_ok=True)
        correr(["xdg-open", str(CARPETA_CLIPS)])


# ---------------------------------------------------------------- capa de Wayland
def biblioteca_capa():
    modo = os.environ.get("BARRA_LAYER_SHELL")
    escritorio = ":".join(os.environ.get(k, "") for k in ("XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP")).lower()
    automatico = os.environ.get("WAYLAND_DISPLAY") and any(
        nombre in escritorio for nombre in ("wayfire", "sway", "hyprland", "river", "labwc"))
    if modo == "0" or not (modo == "1" or automatico):
        return None
    try:
        return ctypes.CDLL("libLayerShellQtInterface.so.6")
    except OSError:
        if modo == "1":
            print("LayerShellQt no está disponible, se usará pantalla completa", file=sys.stderr)
        return None


def configurar_capa(w, lib):
    w.winId()
    obtener = lib._ZN12LayerShellQt6Window3getEP7QWindow
    obtener.restype = ctypes.c_void_p; obtener.argtypes = [ctypes.c_void_p]
    ptr = obtener(sip.unwrapinstance(w.windowHandle()))
    if not ptr:
        raise RuntimeError("LayerShellQt no devolvió una ventana")
    obj = sip.wrapinstance(ptr, QObject)
    propiedades = (
        ("scope", "barra-de-juego", None, None),
        ("layer", 3, "5layer", "8setLayerENS0_5LayerE"),
        ("anchors", 15, "7anchors", "10setAnchorsE6QFlagsINS0_6AnchorEE"),
        ("exclusionZone", -1, None, None),
        ("keyboardInteractivity", 1, "21keyboardInteractivity", "24setKeyboardInteractivityENS0_21KeyboardInteractivityE"),
    )
    for nombre, valor, leer_nativo, escribir_nativo in propiedades:
        obj.setProperty(nombre, valor)
        try:
            actual = obj.property(nombre)
        except TypeError:   # SIP no sabe leer los enum y flags de LayerShellQt
            if not leer_nativo:
                raise
            leer_prop = getattr(lib, "_ZNK12LayerShellQt6Window" + leer_nativo + "Ev")
            leer_prop.restype = ctypes.c_int; leer_prop.argtypes = [ctypes.c_void_p]
            actual = leer_prop(ptr)
        if actual != valor and escribir_nativo:
            # El setter recibe el tipo enum o QFlags original (un entero en la ABI de Qt).
            escribir = getattr(lib, "_ZN12LayerShellQt6Window" + escribir_nativo)
            escribir.restype = None; escribir.argtypes = [ctypes.c_void_p, ctypes.c_int]
            escribir(ptr, valor)
            leer_prop = getattr(lib, "_ZNK12LayerShellQt6Window" + leer_nativo + "Ev")
            leer_prop.restype = ctypes.c_int; leer_prop.argtypes = [ctypes.c_void_p]
            actual = leer_prop(ptr)
        if actual != valor:
            raise RuntimeError(f"no se pudo configurar {nombre}")
    w.capa = True


# ---------------------------------------------------------------- órdenes y arranque
NOMBRE = f"barra-de-juego-{os.getuid()}"
ORDENES = ("fondo", "clip", "captura", "grabar", "mic")


def enviar_orden(orden):
    aviso = QLocalSocket()
    aviso.connectToServer(NOMBRE)
    if not aviso.waitForConnected(300):
        return False
    aviso.write(orden.encode())
    return aviso.bytesToWrite() == 0 or aviso.waitForBytesWritten(300)


def orden_directa(orden):
    if PRUEBA:
        return
    if orden == "mic":
        if not cambiar_microfono():
            print("No se pudo cambiar el micrófono", file=sys.stderr)
    elif orden == "clip":
        print(guardar_clip(), file=sys.stderr)
    elif orden == "captura":
        try:
            cmd = comando_captura(solo_grim=True)
            if cmd is None or correr(cmd) is None:
                print("No se pudo tomar la captura con grim", file=sys.stderr)
        except OSError:
            print("No se pudo crear la carpeta de capturas", file=sys.stderr)
    elif orden == "grabar":
        print("Inicia la barra de juego para grabar", file=sys.stderr)


def main():
    foto = os.environ.get("BARRA_FOTO")
    orden = next((o for o in ORDENES if f"--{o}" in sys.argv), "toggle")
    if not foto:
        if enviar_orden(orden):
            return 0
        if orden not in ("toggle", "fondo"):
            orden_directa(orden)
            return 0
    lib = biblioteca_capa() if not foto else None
    if lib is not None:
        os.environ["QT_WAYLAND_SHELL_INTEGRATION"] = "layer-shell"
    elif os.environ.get("QT_WAYLAND_SHELL_INTEGRATION") == "layer-shell" and not foto:
        os.environ.pop("QT_WAYLAND_SHELL_INTEGRATION")
    app = QApplication(sys.argv)
    app.setApplicationName("Barra de juego")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(ESTILO)
    w = Barra()
    if lib is not None:
        try:
            if not app.platformName().startswith("wayland"):
                raise RuntimeError("Wayland no está activo")
            configurar_capa(w, lib)
        except Exception as error:
            print(f"Layer-shell no disponible ({error}), se usará pantalla completa", file=sys.stderr)
            if app.platformName().startswith("wayland"):
                # Qt lee la integración al iniciar la aplicación, antes de crear la ventana.
                os.environ["BARRA_LAYER_SHELL"] = "0"
                os.execv(sys.executable, [sys.executable, *sys.argv])
    if foto:
        w.resize(1920, 1080)
        for _ in range(49):
            w.actualizar()
        w.medidor.visibilidad(True)
        w.abrir(); w.show(); w.animar_punto()
        QTimer.singleShot(int(os.environ.get("BARRA_ESPERA", "2500")), lambda: app.exit(0 if w.grab().save(foto) else 1))
        return app.exec()
    servidor = QLocalServer()
    servidor.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    if not servidor.listen(NOMBRE):
        if enviar_orden(orden):
            return 0
        QLocalServer.removeServer(NOMBRE)
        if not servidor.listen(NOMBRE):
            print("No se pudo abrir el socket de la barra de juego", file=sys.stderr)
            return 1

    acciones = {
        b"toggle": w.alternar,
        b"fondo": lambda: None,
        b"clip": lambda: w.capturar("Últimos 30 s"),
        b"captura": lambda: w.capturar("Captura"),
        b"grabar": w.grabar,
        b"mic": lambda: w.mic.toggle() if PRUEBA else w.medidor.tareas.put(("mic", "toggle")),
    }

    def llega():
        while servidor.hasPendingConnections():
            c = servidor.nextPendingConnection()
            def leer_orden(c=c):
                datos = bytes(c.peek(c.bytesAvailable()))
                if datos in acciones:
                    c.readAll()
                    acciones[datos]()
                    c.disconnectFromServer()
                elif not any(o.startswith(datos) for o in acciones):
                    c.disconnectFromServer()
            c.readyRead.connect(leer_orden)
            c.disconnected.connect(c.deleteLater)
            leer_orden()
    servidor.newConnection.connect(llega)
    if orden != "fondo":
        w.mostrar()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
