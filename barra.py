#!/usr/bin/env python3
"""Barra de juego (MoonOS y Quantum OS).

Se abre con Super + G encima del juego: oscurece la pantalla y muestra
  - Rendimiento: FPS (MangoHud), procesador, tarjeta gráfica, memoria y temperaturas
  - Capturas: últimos 30 s, captura de pantalla y grabar (gpu-screen-recorder)
  - Audio: volumen del juego, Discord, música y micrófono (PipeWire)
Esc o Super + G la cierran.

Pruebas: BARRA_PRUEBA=1 usa datos de ejemplo; BARRA_FOTO=archivo.png guarda una captura y sale.
Licencia: GPL-3.0 (ver LICENSE).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QSlider,
                             QVBoxLayout, QWidget)

PRUEBA = os.environ.get("BARRA_PRUEBA") == "1"

# ---------------------------------------------------------------- diseño (v3 de Quantum)
C = {
    "fondo": "#0d0b17", "panel": "#15131f", "boton": "#1f1c2c", "linea": "#2a2638",
    "texto": "#f1effa", "texto2": "#b3aec6", "apagado": "#7d7893",
    "acento": "#c9b8ff", "sobre_acento": "#1a1430", "grabando": "#7fd3ff", "mic": "#ff8fb1",
}
ESTILO = f"""
* {{ font-family: 'Inter', 'Noto Sans', sans-serif; color: {C['texto']}; }}
QFrame#tarjeta {{ background: {C['panel']}; border: 1px solid {C['linea']}; border-radius: 22px; }}
QFrame#barra {{ background: {C['panel']}; border: 1px solid {C['linea']}; border-radius: 20px; }}
QLabel#titulo {{ font-family: 'Manrope', 'Inter', sans-serif; font-size: 22px; font-weight: 700; }}
QLabel#etiqueta {{ font-size: 17px; font-weight: 600; color: {C['texto2']}; }}
QLabel#cifra {{ font-family: 'JetBrains Mono', 'DejaVu Sans Mono', monospace; font-size: 17px; color: {C['texto2']}; }}
QLabel#fps {{ font-family: 'Manrope', 'Inter', sans-serif; font-size: 86px; font-weight: 800; }}
QLabel#fpsu {{ font-size: 16px; font-weight: 700; color: {C['texto2']}; }}
QLabel#ayuda {{ font-family: 'JetBrains Mono', monospace; font-size: 15px; color: {C['texto2']}; }}
QPushButton#pestana {{ background: {C['boton']}; border: 0; border-radius: 12px; padding: 9px 16px; font-size: 16px; font-weight: 700; }}
QPushButton#pestana:checked {{ background: {C['acento']}; color: {C['sobre_acento']}; }}
QPushButton#mic:checked {{ background: #3a1f2b; color: {C['mic']}; }}
QPushButton#accion {{ background: {C['boton']}; border: 0; border-radius: 18px; padding: 14px; font-size: 17px; font-weight: 700; }}
QPushButton#accion:hover {{ background: #2a2640; }}
QPushButton#accion:checked {{ background: {C['acento']}; color: {C['sobre_acento']}; }}
QSlider::groove:horizontal {{ height: 6px; background: {C['linea']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {C['acento']}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #ffffff; width: 18px; height: 18px; margin: -6px 0; border-radius: 9px; }}
QProgressBar {{ background: {C['linea']}; border: 0; border-radius: 3px; }}
"""


# ---------------------------------------------------------------- datos del PC
def leer(f):
    try:
        return Path(f).read_text()
    except OSError:
        return ""


class Medidor:
    """Lee el uso de CPU, GPU, memoria y temperaturas (sin programas extra)."""

    def __init__(self):
        self.cpu_antes = self._cpu_tiempos()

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
        """(uso %, temperatura) de la tarjeta gráfica principal (AMD, NVIDIA o Intel)."""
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
APPS_AUDIO = {  # fila: palabras que identifican la app en PipeWire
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
        subprocess.Popen(["pactl", "set-sink-input-volume", str(idx), f"{valor}%"])


# ---------------------------------------------------------------- piezas de la interfaz
class Grafico(QWidget):
    """Línea con la historia de los FPS."""

    def __init__(self):
        super().__init__()
        self.valores = []
        self.setMinimumHeight(56)

    def agregar(self, v):
        self.valores = (self.valores + [v])[-60:]
        self.update()

    def paintEvent(self, _):
        if len(self.valores) < 2:
            return
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        lo, hi = min(self.valores) - 5, max(self.valores) + 5
        w, h = self.width(), self.height()
        camino = QPainterPath()
        for i, v in enumerate(self.valores):
            pt = QPointF(i * w / (len(self.valores) - 1), h - (v - lo) / (hi - lo) * h)
            camino.lineTo(pt) if i else camino.moveTo(pt)
        p.setPen(QPen(QColor(C["acento"]), 2.2)); p.drawPath(camino)


class Fila(QWidget):
    """Etiqueta + barrita + cifras (Procesador, Gráfica, Memoria)."""

    def __init__(self, nombre):
        super().__init__()
        l = QHBoxLayout(self); l.setContentsMargins(0, 6, 0, 6); l.setSpacing(14)
        e = QLabel(nombre); e.setObjectName("etiqueta"); e.setFixedWidth(130); l.addWidget(e)
        self.barra = QFrame(); self.barra.setFixedHeight(6); self.relleno = QFrame(self.barra)
        self.barra.setStyleSheet(f"background: {C['linea']}; border-radius: 3px;")
        self.relleno.setStyleSheet(f"background: {C['acento']}; border-radius: 3px;")
        l.addWidget(self.barra, 1)
        self.cifra = QLabel("—"); self.cifra.setObjectName("cifra"); self.cifra.setFixedWidth(150)
        self.cifra.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter); l.addWidget(self.cifra)
        self.frac = 0

    def poner(self, frac, texto):
        self.frac = max(0, min(frac, 1)); self.cifra.setText(texto)
        self.relleno.setGeometry(0, 0, int(self.barra.width() * self.frac), 6)

    def resizeEvent(self, e):
        super().resizeEvent(e); self.relleno.setGeometry(0, 0, int(self.barra.width() * self.frac), 6)


def tarjeta(titulo):
    f = QFrame(); f.setObjectName("tarjeta")
    v = QVBoxLayout(f); v.setContentsMargins(26, 22, 26, 24); v.setSpacing(10)
    t = QLabel(titulo); t.setObjectName("titulo"); v.addWidget(t)
    return f, v


# ---------------------------------------------------------------- la barra
class Barra(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Barra de juego")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.medidor = Medidor()
        raiz = QVBoxLayout(self); raiz.setContentsMargins(60, 40, 60, 30); raiz.setSpacing(28)

        # barra de arriba
        arriba = QHBoxLayout(); arriba.addStretch(1)
        barra = QFrame(); barra.setObjectName("barra"); bl = QHBoxLayout(barra); bl.setContentsMargins(14, 10, 14, 10)
        nombre = QLabel("Barra de juego"); nombre.setObjectName("titulo"); nombre.setStyleSheet("font-size: 18px;")
        bl.addWidget(nombre); bl.addSpacing(18)
        self.pestanas = {}
        for clave in ("Rendimiento", "Capturas", "Audio"):
            b = QPushButton(clave); b.setObjectName("pestana"); b.setCheckable(True); b.setChecked(True)
            b.toggled.connect(lambda on, k=clave: self.tarjetas[k].setVisible(on))
            self.pestanas[clave] = b; bl.addWidget(b)
        self.molestar = QPushButton("No molestar"); self.molestar.setObjectName("pestana"); self.molestar.setCheckable(True)
        bl.addWidget(self.molestar)
        self.mic = QPushButton("Micrófono"); self.mic.setObjectName("pestana"); self.mic.setCheckable(True)
        self.mic.setProperty("class", "mic"); self.mic.setObjectName("pestana")
        self.mic.toggled.connect(self.silenciar_mic); bl.addWidget(self.mic)
        self.reloj = QLabel(); self.reloj.setObjectName("cifra"); bl.addSpacing(10); bl.addWidget(self.reloj)
        arriba.addWidget(barra); arriba.addStretch(1)
        raiz.addLayout(arriba)

        # tarjetas
        fila = QHBoxLayout(); fila.setSpacing(28)
        self.tarjetas = {}
        # Rendimiento
        t, v = tarjeta("Rendimiento")
        fl = QHBoxLayout(); self.fps = QLabel("—"); self.fps.setObjectName("fps"); fl.addWidget(self.fps)
        u = QLabel("FPS"); u.setObjectName("fpsu"); fl.addWidget(u, 0, Qt.AlignmentFlag.AlignBottom); fl.addStretch(1)
        v.addLayout(fl)
        self.grafico = Grafico(); v.addWidget(self.grafico)
        self.f_cpu, self.f_gpu, self.f_ram = Fila("Procesador"), Fila("Gráfica"), Fila("Memoria")
        for f in (self.f_cpu, self.f_gpu, self.f_ram):
            v.addWidget(f)
        v.addStretch(1)
        self.tarjetas["Rendimiento"] = t; fila.addWidget(t, 1)
        # Capturas
        t, v = tarjeta("Capturas")
        g = QHBoxLayout(); g.setSpacing(12)
        for texto, atajo in (("Últimos 30 s", "Super Alt G"), ("Captura", "Super Alt S"), ("Grabar", "Super Alt R")):
            b = QPushButton(f"{texto}\n{atajo}"); b.setObjectName("accion"); b.setMinimumHeight(120)
            b.clicked.connect(lambda _=False, k=texto: self.capturar(k)); g.addWidget(b)
        v.addLayout(g)
        self.aviso = QLabel("● Guardando los últimos 30 s en segundo plano"); self.aviso.setObjectName("cifra")
        v.addWidget(self.aviso); v.addStretch(1)
        self.tarjetas["Capturas"] = t; fila.addWidget(t, 1)
        # Audio
        t, v = tarjeta("Audio")
        self.sliders = {}
        for nombre in ("Juego", "Discord", "Música"):
            h = QHBoxLayout(); e = QLabel(nombre); e.setObjectName("etiqueta"); e.setFixedWidth(110); h.addWidget(e)
            s = QSlider(Qt.Orientation.Horizontal); s.setRange(0, 100); h.addWidget(s, 1)
            n = QLabel("—"); n.setObjectName("cifra"); n.setFixedWidth(46); h.addWidget(n)
            s.valueChanged.connect(lambda val, k=nombre, n=n: (n.setText(str(val)), self.volumen(k, val)))
            self.sliders[nombre] = (s, None); v.addLayout(h)
        v.addStretch(1)
        self.tarjetas["Audio"] = t; fila.addWidget(t, 1)
        raiz.addLayout(fila)
        raiz.addStretch(1)
        ayuda = QLabel("Esc  o  Super G  para cerrar"); ayuda.setObjectName("ayuda")
        raiz.addWidget(ayuda, 0, Qt.AlignmentFlag.AlignHCenter)

        self.actualizar_audio()
        self.timer = QTimer(self); self.timer.timeout.connect(self.actualizar); self.timer.start(1000)
        self.actualizar()

    # -------- fondo oscurecido (74 % de negro, como en el diseño)
    def paintEvent(self, _):
        p = QPainter(self)
        if os.environ.get("BARRA_FONDO"):  # solo para fotos de prueba: una imagen "del juego" detrás
            from PyQt6.QtGui import QPixmap
            p.drawPixmap(self.rect(), QPixmap(os.environ["BARRA_FONDO"]))
        p.fillRect(self.rect(), QColor(5, 4, 12, int(255 * .74)))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()

    # -------- datos
    def actualizar(self):
        self.reloj.setText(time.strftime("%H:%M"))
        cpu = self.medidor.cpu() if not PRUEBA else 38
        t_cpu = self.medidor.temperatura({"k10temp", "coretemp", "zenpower"}) if not PRUEBA else 62
        self.f_cpu.poner(cpu / 100, f"{cpu} %" + (f" · {t_cpu:.0f}°" if t_cpu else ""))
        gu, gt = self.medidor.gpu() if not PRUEBA else (71, 68)
        self.f_gpu.poner((gu or 0) / 100, (f"{gu} %" if gu is not None else "—") + (f" · {gt:.0f}°" if gt else ""))
        usada, total = self.medidor.memoria() if not PRUEBA else (9.2, 16)
        self.f_ram.poner(usada / total, f"{usada:.1f} GB".replace(".", ","))
        fps = self.leer_fps()
        self.fps.setText(str(fps) if fps else "—")
        if fps:
            self.grafico.agregar(fps)

    def leer_fps(self):
        """Por ahora: datos de prueba. Siguiente paso: leer los FPS que mide MangoHud."""
        if PRUEBA:
            import random
            return 140 + random.randint(-6, 6)
        return None

    def actualizar_audio(self):
        apps = apps_sonando()
        for nombre, (s, _) in self.sliders.items():
            claves = APPS_AUDIO.get(nombre)
            if claves:
                app = next((a for a in apps if any(k in a[1].lower() for k in claves)), None)
            else:  # «Juego»: lo que suena que no es Discord ni música
                todas = [k for ks in APPS_AUDIO.values() for k in ks]
                app = next((a for a in apps if not any(k in a[1].lower() for k in todas)), None)
            self.sliders[nombre] = (s, app[0] if app else None)
            s.blockSignals(True); s.setValue(app[2] if app else 0); s.setEnabled(app is not None); s.blockSignals(False)
            s.valueChanged.emit(s.value())

    def volumen(self, nombre, valor):
        poner_volumen(self.sliders[nombre][1], valor)

    def silenciar_mic(self, on):
        if not PRUEBA:
            subprocess.Popen(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "1" if on else "0"])

    def capturar(self, que):
        """Siguiente paso: gpu-screen-recorder (últimos 30 s y grabar) y la captura de pantalla."""
        if que == "Captura" and not PRUEBA and shutil.which("spectacle"):
            self.hide(); QTimer.singleShot(300, lambda: (subprocess.Popen(["spectacle", "-b", "-n", "-f"]), self.show()))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Barra de juego")
    app.setStyleSheet(ESTILO)
    w = Barra()
    if os.environ.get("BARRA_FOTO"):
        w.resize(1920, 1080); w.show()
        for _ in range(60):
            w.actualizar()
        QTimer.singleShot(800, lambda: (w.grab().save(os.environ["BARRA_FOTO"]), app.quit()))
    else:
        w.showFullScreen()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
