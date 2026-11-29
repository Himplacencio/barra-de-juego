# Barra de juego

Una barra de juego para Linux, al estilo de la Xbox Game Bar: se abre con **Super + G** encima de
cualquier juego y muestra el rendimiento, guarda clips y capturas y controla el volumen de cada app.

Hecha en conjunto por **MoonOS** y **Quantum OS**, dos distribuciones basadas en Arch Linux.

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

## Estado

En desarrollo. El diseño (v3) está hecho; ahora se está programando.

## Licencia

GPL-3.0: puedes usar, copiar y modificar el código; si publicas algo basado en él, también tiene que
ser libre y dar crédito. Ver [LICENSE](LICENSE).
