# Barra de juego

Una barra de juego para Linux, al estilo de la Xbox Game Bar: se abre con **Super + G** encima de
cualquier juego y muestra el rendimiento, guarda clips y capturas y controla el volumen de cada app.

Hecha en conjunto por **MoonOS** y **Quantum Linux** ([QuantumLinux-arch](https://github.com/QuantumLinux-arch)),
dos distribuciones basadas en Arch Linux.

![La barra abierta encima de un juego](capturas/barra-v3.png)

## Qué tendrá

- **Rendimiento:** FPS, procesador, tarjeta gráfica, memoria y temperaturas, con un contador chico
  que se puede dejar fijo en una esquina mientras juegas.
- **Capturas:** captura de pantalla, guardar los **últimos 30 segundos** y grabar, con acceso a las
  últimas capturas y a su carpeta.
- **Audio:** volumen separado para el juego, Discord y la música, y silenciar el micrófono.
- **No molestar** mientras juegas.

## Atajos

| Acción | Atajo |
|---|---|
| Abrir y cerrar la barra | Super + G |
| Cerrar la barra | Esc |
| Guardar los últimos 30 s | Super + Alt + G |
| Captura de pantalla | Super + Alt + S |
| Empezar o parar de grabar | Super + Alt + R |
| Silenciar el micrófono | Super + Alt + M |

## Cómo funciona por dentro

- **FPS, CPU y GPU:** MangoHud.
- **Clips y grabación:** gpu-screen-recorder (gasta muy poco).
- **Volumen por app y micrófono:** PipeWire (`wpctl`, `pactl`).

## Autores

- **Diseño:** Quantum Linux — [ficha de diseño v3](https://quantumlinux-arch.github.io/moonos/barra-de-juego.html)
- **Código:** MoonOS

## Estado

En desarrollo.

- [x] Panel encima del juego, barra de arriba, tarjetas y animaciones de abrir y cerrar
- [x] Procesador, tarjeta gráfica, memoria y temperaturas reales
- [x] Volumen por app y silenciar el micrófono (PipeWire)
- [x] Queda abierta en segundo plano: `barra.py --fondo` al iniciar sesión y `barra.py` muestra u oculta
- [x] No se cierra si falta un programa (pactl, wpctl, xdg-open…); la tarjeta gráfica se lee en otro hilo
  y solo con la barra abierta; el volumen se aplica 80 ms después de soltar
- [x] Capturas con grim (Wayfire, Sway) o spectacle (KDE)
- [ ] Capa de Wayland (layer-shell) para quedar sobre juegos en pantalla completa en wlroots
  (`BARRA_LAYER_SHELL=1`, experimental: falta probarlo en Wayfire)
- [ ] FPS reales con MangoHud
- [ ] Últimos 30 s y grabar con gpu-screen-recorder
- [ ] Atajo Super + G y contador fijo en la esquina

## Probarla

```
BARRA_PRUEBA=1 python3 barra.py      # con datos de ejemplo
python3 barra.py --fondo             # arrancar escondida (al iniciar sesión)
python3 barra.py                     # mostrar u ocultar (para el atajo Super + G)
```

Atajo en Wayfire (`~/.config/wayfire.ini`):

```ini
[command]
binding_barra = <super> KEY_G
command_barra = python3 /ruta/a/barra.py
```

Necesita Python 3 y PyQt6 (`sudo pacman -S python-pyqt6 qt6-svg`).

## Cómo proponer cambios

Haz un *fork*, crea una rama y abre un **Pull Request**. No hace falta acceso al repositorio.

## Licencia

GPL-3.0: puedes usar, copiar y modificar el código; si publicas algo basado en él, también tiene que
ser libre y dar crédito. Ver [LICENSE](LICENSE).
