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
- [x] Capa de Wayland (layer-shell) por encima del panel, con fondo oscurecido y cierre con Esc
- [x] Atajos globales en Wayfire para la barra, las capturas, los clips, la grabación y el micrófono
- [x] Últimos 30 s y grabación con gpu-screen-recorder
- [x] Animaciones de rodillo para los FPS, relleno de pestañas y desenfoque de tarjetas
- [ ] FPS reales con MangoHud
- [ ] Contador fijo en la esquina

## Instalar en Wayfire

Necesitas Python 3, PyQt6, los módulos Qt6 SVG y Wayland y LayerShellQt 6. Para capturas, clips
y audio necesitas también `grim`, `gpu-screen-recorder` y PipeWire con `wpctl` y `pactl`.

```sh
sh instalar/instalar.sh
```

El instalador copia la barra y el servicio a tu cuenta y recarga systemd de usuario. Asegúrate
de que `~/.local/bin` esté en el `PATH` de Wayfire y de que los plugins `autostart` y `command`
estén habilitados. Pega estas entradas en las secciones correspondientes de `~/.config/wayfire.ini`:

```ini
[autostart]
barra_de_juego = barra-de-juego --fondo

[command]
binding_barra = <super> KEY_G
command_barra = barra-de-juego
binding_barra_clip = <super> <alt> KEY_G
command_barra_clip = barra-de-juego --clip
binding_barra_captura = <super> <alt> KEY_S
command_barra_captura = barra-de-juego --captura
binding_barra_grabar = <super> <alt> KEY_R
command_barra_grabar = barra-de-juego --grabar
binding_barra_mic = <super> <alt> KEY_M
command_barra_mic = barra-de-juego --mic
```

En la tarjeta **Capturas**, activa **Guardar los últimos 30 s** para encender y habilitar
`barra-clips.service`. El servicio mantiene un búfer del primer monitor. El botón **Últimos 30 s**
guarda ese búfer en `~/Videos/Clips`. Apaga el interruptor para detener y deshabilitar el servicio.
Las grabaciones manuales también se guardan en esa carpeta.

## Probarla

```
BARRA_PRUEBA=1 python3 barra.py      # con datos de ejemplo
python3 barra.py --fondo             # arrancar escondida (al iniciar sesión)
python3 barra.py                     # mostrar u ocultar (para el atajo Super + G)
```

Puedes pasar estas órdenes a `barra-de-juego` o a `python3 barra.py`:

| Orden | Acción |
|---|---|
| `--clip` | Guarda los últimos 30 s si el servicio está activo. |
| `--captura` | Toma una captura y la guarda en `~/Imágenes/Capturas`. Si la barra no está en ejecución, usa `grim`. |
| `--grabar` | Empieza o detiene una grabación. Necesita la barra en segundo plano o visible. |
| `--mic` | Silencia o activa el micrófono predeterminado. |

- `BARRA_LAYER_SHELL=1` fuerza layer-shell y `BARRA_LAYER_SHELL=0` lo apaga. Por defecto se activa
  en Wayfire, Sway, Hyprland, River y Labwc si la sesión usa Wayland y LayerShellQt 6 está disponible.
- `BARRA_SIN_ANIMACION=1` desactiva todas las animaciones de la barra.

Si la barra ya está en segundo plano, reiníciala para aplicar cambios a estas variables.

## Cómo proponer cambios

Haz un *fork*, crea una rama y abre un **Pull Request**. No hace falta acceso al repositorio.

## Licencia

GPL-3.0: puedes usar, copiar y modificar el código; si publicas algo basado en él, también tiene que
ser libre y dar crédito. Ver [LICENSE](LICENSE).
