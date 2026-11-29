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
En Wayland con wlroots (Wayfire, Sway…) BARRA_LAYER_SHELL=1 la pone como capa (layer-shell, con LayerShellQt).

Pruebas: BARRA_PRUEBA=1 usa datos de ejemplo; BARRA_FOTO=archivo.png guarda una captura y sale;
BARRA_FONDO=imagen pone una imagen detrás (para las fotos).
Licencia: GPL-3.0 (ver LICENSE). Íconos: Lucide (ISC).
"""
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from PyQt6.QtCore import (QByteArray, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer,
                          QVariantAnimation)
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QSlider,
                             QVBoxLayout, QWidget)

PRUEBA = os.environ.get("BARRA_PRUEBA") == "1"
HOME = Path.home()
CARPETA_CLIPS = HOME / "Videos" / "Clips"
CARPETA_CAPTURAS = HOME / "Imágenes" / "Capturas"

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
QPushButton#pestana:checked {{ background: {C['acc']}; color: {C['acc_ink']}; }}
QPushButton#pestana[silencio="true"] {{ background: {C['rosa_soft']}; color: {C['rosa']}; }}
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


# ---------------------------------------------------------------- datos del PC
def leer(f):
    try:
        return Path(f).read_text()
    except OSError:
        return ""


class Medidor:
    """Lee el uso de CPU, GPU, memoria y temperaturas (sin programas extra).
    La tarjeta gráfica se lee en otro hilo (nvidia-smi puede tardar) y solo mientras la barra se ve."""

    def __init__(self):
        self.cpu_antes = self._cpu_tiempos()
        self.gpu_ultimo = (None, None)
        self.activo = threading.Event()
        threading.Thread(target=self._hilo_gpu, daemon=True).start()

    def _hilo_gpu(self):
        while True:
            self.activo.wait()
            self.gpu_ultimo = self.gpu()
            time.sleep(1.0)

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
    "Discord": ("discord", "webcord", "vesktop"),
    "Música": ("spotify", "rhythmbox", "elisa", "strawberry", "vlc"),
}


def apps_sonando():
    """Lista de (id, nombre, volumen 0-100) de lo que suena ahora."""
    if PRUEBA:
        return [(1, "carreras-neon", 80), (2, "Discord", 55), (3, "Spotify", 30)]
    try:
        datos = json.loads(subprocess.run(["pactl", "-f", "json", "list", "sink-inputs"],
                                          capture_output=True, text=True, timeout=3).stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    out = []
    for e in datos:
        p = e.get("properties", {})
        nombre = p.get("application.name") or p.get("application.process.binary") or "?"
        vol = next(iter(e.get("volume", {}).values()), {}).get("value_percent", "100%")
        out.append((e.get("index"), nombre, int(str(vol).rstrip("%") or 100)))
    return out


def poner_volumen(idx, valor):
    if not PRUEBA and idx is not None:
        correr(["pactl", "set-sink-input-volume", str(idx), f"{valor}%"])


def microfono():
    """(volumen 0-100, silenciado) del micrófono predeterminado."""
    if PRUEBA:
        return 70, True
    try:
        out = subprocess.run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SOURCE@"], capture_output=True, text=True, timeout=2).stdout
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
        t = QLabel(texto); t.setStyleSheet(f"font-size: 17.5px; font-weight: 600; color: {tinta}; background: transparent;")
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
SALIDA = QEasingCurve.Type.OutCubic
ENTRADA = QEasingCurve.Type.InCubic


class Barra(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Barra de juego")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.medidor = Medidor()
        self.oscuro = 0.74
        self.animaciones = []
        self.cerrando = False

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
            bt = self.boton_pestana(clave, ic, True)
            bt.toggled.connect(lambda on, k=clave: self.tarjetas[k].setVisible(on))
            self.pestanas[clave] = bt; h.addWidget(bt)
        self.molestar = self.boton_pestana("No molestar", "moon", False); h.addWidget(self.molestar)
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
        self.fps = QLabel("—"); self.fps.setObjectName("fps"); fl.addWidget(self.fps, 0, Qt.AlignmentFlag.AlignBottom)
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
        v.addLayout(g); v.addSpacing(16)
        r = QHBoxLayout(); r.setSpacing(10)
        self.punto = QLabel(); self.punto.setFixedSize(10, 10)
        self.punto.setStyleSheet(f"background: {C['cele']}; border-radius: 5px;")
        r.addWidget(self.punto); g2 = QLabel("Guardando los últimos 30 s en segundo plano"); g2.setObjectName("grabando")
        r.addWidget(g2, 1); v.addLayout(r); v.addSpacing(16)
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
            self.canales[nombre] = {"slider": s, "num": n, "cuadro": cuadro, "id": None, "espera": espera}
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

    def boton_pestana(self, texto, ic, on):
        b = QPushButton("\u2002" + texto); b.setObjectName("pestana"); b.setCheckable(True); b.setChecked(on)   # \u2002: ~9 px entre ícono y texto
        b.setIconSize(QSize(22, 22)); b.setCursor(Qt.CursorShape.PointingHandCursor)
        pintar = lambda s, b=b, ic=ic: b.setIcon(icono(ic, C["acc_ink"] if s else C["muted"], 22))
        b.toggled.connect(pintar); pintar(on)
        return b

    # -------- posiciones (diseño hecho para 1920 × 1080)
    def colocar(self):
        self.arriba.adjustSize()
        self.arriba.move((self.width() - self.arriba.width()) // 2, 26)
        x = (self.width() - (3 * 560 + 2 * 20)) // 2
        for i, t in enumerate(self.tarjetas.values()):
            t.adjustSize(); t.base = QPoint(x + i * 580, 138); t.move(t.base)
        self.ayuda.adjustSize()
        self.ayuda.move((self.width() - self.ayuda.width()) // 2, self.height() - 26 - self.ayuda.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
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
        self.animaciones.append(a)
        if retraso:
            QTimer.singleShot(retraso, a.start)
        else:
            a.start()
        return a

    def abrir(self):
        self.colocar()
        self.oscuro = 0.0
        self.animar(None, None, 0.0, 0.74, 400, al_cambiar=lambda v: (setattr(self, "oscuro", v), self.update()))
        # barra de arriba: baja 30 px con rebote; las pastillas aparecen una tras otra
        y = self.arriba.y()
        self.arriba.move(self.arriba.x(), y - 30)
        self.animar(self.arriba, b"pos", QPoint(self.arriba.x(), y - 30), QPoint(self.arriba.x(), y), 500, 50,
                    QEasingCurve.Type.OutBack)
        for i, p in enumerate(self.pastillas):
            ef = QGraphicsOpacityEffect(p); ef.setOpacity(0); p.setGraphicsEffect(ef)
            self.animar(ef, b"opacity", 0.0, 1.0, 300, 50 + 60 * i)
        # tarjetas: suben 36 px y aparecen en cascada (300 ms + 120 ms entre cada una)
        for i, t in enumerate(self.tarjetas.values()):
            ef = QGraphicsOpacityEffect(t); ef.setOpacity(0); t.setGraphicsEffect(ef)
            t.move(t.base + QPoint(0, 36))
            a = self.animar(ef, b"opacity", 0.0, 1.0, 550, 300 + 120 * i)
            a.finished.connect(lambda t=t: t.setGraphicsEffect(None))   # sin efecto encima: el punto puede respirar
            self.animar(t, b"pos", t.base + QPoint(0, 36), t.base, 550, 300 + 120 * i)
        # barras de CPU, GPU y memoria: crecen desde 0 con rebote (600 ms + 80 ms entre cada una)
        for i, f in enumerate((self.f_cpu, self.f_gpu, self.f_ram)):
            f.pista.escala = 0.0
            self.animar(None, None, 0.0, 1.0, 900, 600 + 80 * i, QEasingCurve.Type.OutBack,
                        lambda v, pista=f.pista: (setattr(pista, "escala", v), pista.update()))
        # punto «grabando»: respira (opacidad 45 % ↔ 100 %, ciclo 1,3 s)
        a = QVariantAnimation(self); a.setDuration(1300); a.setLoopCount(-1)
        a.setKeyValueAt(0, 0.45); a.setKeyValueAt(0.5, 1.0); a.setKeyValueAt(1, 0.45)
        a.valueChanged.connect(lambda v: self.punto.setStyleSheet(
            f"background: rgba(166,220,255,{int(255 * v)}); border-radius: 5px;"))
        a.start(); self.animaciones.append(a)

    def cerrar(self):
        if self.cerrando:
            return
        self.cerrando = True
        for i, t in enumerate(reversed(list(self.tarjetas.values()))):
            ef = QGraphicsOpacityEffect(t); t.setGraphicsEffect(ef)
            self.animar(ef, b"opacity", 1.0, 0.0, 350, 70 * i, ENTRADA)
            self.animar(t, b"pos", t.pos(), t.pos() + QPoint(0, 40), 350, 70 * i, ENTRADA)
        self.animar(None, None, self.oscuro, 0.0, 400, 150, ENTRADA,
                    lambda v: (setattr(self, "oscuro", v), self.update()))
        QTimer.singleShot(560, lambda: self.ocultar(animado=False))

    def mostrar(self):
        self.cerrando = False
        self.medidor.activo.set(); self.timer.start(600)
        self.actualizar_audio(); self.actualizar()
        self.showFullScreen(); self.raise_(); self.activateWindow()
        QTimer.singleShot(0, self.abrir)

    def ocultar(self, animado=True):
        if animado and self.isVisible():
            return self.cerrar()
        self.medidor.activo.clear(); self.timer.stop()      # cerrada no gasta nada
        self.hide()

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
        self.fps.setText(str(fps) if fps else "—")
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
        todas = [k for ks in APPS_AUDIO.values() for k in ks]
        for nombre, c in self.canales.items():
            s = c["slider"]
            if nombre == "Micrófono":
                vol, mudo = microfono()
                s.blockSignals(True); s.setValue(vol); s.blockSignals(False)
                self.mic.blockSignals(True); self.mic.setChecked(mudo); self.mic.blockSignals(False)
                self.pintar_mic(mudo)
                continue
            claves = APPS_AUDIO.get(nombre)
            if claves:
                app = next((a for a in apps if any(k in a[1].lower() for k in claves)), None)
            else:  # «Juego»: lo que suena que no es Discord ni música
                app = next((a for a in apps if not any(k in a[1].lower() for k in todas)), None)
            c["id"] = app[0] if app else None
            s.blockSignals(True); s.setValue(app[2] if app else 0); s.setEnabled(app is not None); s.blockSignals(False)
            c["num"].setText(str(s.value()) if app else "—")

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
            correr(["wpctl", "set-volume", "@DEFAULT_AUDIO_SOURCE@", f"{valor / 100:.2f}"])
        else:
            poner_volumen(c["id"], valor)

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

    def silenciar_mic(self, on):
        if not PRUEBA:
            correr(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if on else "0"])
        self.pintar_mic(on)

    def capturar(self, que):
        """Siguiente paso: gpu-screen-recorder (últimos 30 s y grabar)."""
        if que != "Captura" or PRUEBA:
            return
        CARPETA_CAPTURAS.mkdir(parents=True, exist_ok=True)
        destino = str(CARPETA_CAPTURAS / time.strftime("Captura %Y-%m-%d %H-%M-%S.png"))
        if shutil.which("grim"):            # Wayfire, Sway y otros wlroots
            cmd = ["grim", destino]
        elif shutil.which("spectacle"):     # KDE Plasma
            cmd = ["spectacle", "-b", "-n", "-f", "-o", destino]
        else:
            return
        self.ocultar(animado=False)
        QTimer.singleShot(300, lambda: correr(cmd))

    def abrir_carpeta(self):
        CARPETA_CLIPS.mkdir(parents=True, exist_ok=True)
        correr(["xdg-open", str(CARPETA_CLIPS)])


NOMBRE = f"barra-de-juego-{os.getuid()}"


def main():
    foto = os.environ.get("BARRA_FOTO")
    if not foto:
        # ¿ya hay una barra abierta en segundo plano? se le pide que se muestre u oculte y listo
        aviso = QLocalSocket()
        aviso.connectToServer(NOMBRE)
        if aviso.waitForConnected(300):
            aviso.write(b"fondo" if "--fondo" in sys.argv else b"toggle"); aviso.waitForBytesWritten(300)
            return 0
        if os.environ.get("BARRA_LAYER_SHELL") == "1" and os.environ.get("WAYLAND_DISPLAY"):
            # experimental: la ventana como capa (layer-shell) para quedar sobre el juego en wlroots
            os.environ.setdefault("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell")
    app = QApplication(sys.argv)
    app.setApplicationName("Barra de juego")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(ESTILO)
    w = Barra()
    if foto:
        w.resize(1920, 1080); w.medidor.activo.set(); w.show()
        for _ in range(49):
            w.actualizar()
        QTimer.singleShot(50, w.abrir)
        QTimer.singleShot(int(os.environ.get("BARRA_ESPERA", "2500")), lambda: (w.grab().save(foto), app.quit()))
        return app.exec()
    servidor = QLocalServer()
    QLocalServer.removeServer(NOMBRE)
    servidor.listen(NOMBRE)

    def llega():
        c = servidor.nextPendingConnection()
        c.waitForReadyRead(300)
        if bytes(c.readAll()) == b"toggle":
            w.alternar()
        c.disconnectFromServer()
    servidor.newConnection.connect(llega)
    if "--fondo" not in sys.argv:
        w.mostrar()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
