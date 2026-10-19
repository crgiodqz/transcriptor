# Transcriptor

App de escritorio para transcribir con la API de OpenAI.

- **Audio rápido**: audios de WhatsApp o videos → texto limpio, copiado solo al portapapeles. Usa `gpt-transcribe`.
- **Subtítulos**: video o link → `.srt`, `.txt` y/o `.words.json` (tiempo de cada palabra, en el formato de
  HyperFrames: se copia como `transcript.json`). Usa `whisper-1`, el único modelo que da el tiempo de cada palabra.

## Requisito (una sola vez)

Python 3.10 o más nuevo. Si no lo tenés, bajalo de https://www.python.org/downloads/ y en el instalador marcá
**"Add Python to PATH"**.

## Los tres .bat

| Archivo | Para qué |
|---|---|
| `abrir_app.bat` | Abre la app. La primera vez tarda unos minutos porque instala las librerías y descarga ffmpeg y yt-dlp. |
| `probar.bat` | Corre las pruebas automáticas. No gastan crédito de OpenAI. Al final dice **TODO OK** o qué falló. |
| `crear_exe.bat` | Corre las pruebas, genera el .exe y lo **instala**: queda en `%LOCALAPPDATA%\Programs\Transcriptor` con accesos directos en el Escritorio y el menú Inicio. Volvé a correrlo cada vez que haya una versión nueva (con la app cerrada). |

`_comun.bat` lo usan los otros tres; no hace falta abrirlo.

## Dónde queda cada cosa

- **Perfiles de cliente**: los de siempre, en `Documentos\clientes` (`<cliente>.txt` + `contexto_global.txt`).
  Los datos nuevos (glosario, idioma, notas) se guardan en un `<cliente>.json` al lado. Los `.txt` no cambian
  de formato.
- **API key**: en el Administrador de credenciales de Windows (buscá "Transcriptor"). No queda en ningún archivo.
- **Ajustes, historial y registro**: `%APPDATA%\Transcriptor` (pegá eso en la barra del Explorador).
- **yt-dlp actualizado**: `%APPDATA%\Transcriptor\bin`. El que viene dentro del .exe no se puede modificar,
  así que "Actualizar yt-dlp" baja una copia ahí y la app usa esa.

## Cómo está armado (para quien siga el código)

```
app/core/       núcleo sin interfaz (se prueba solo)
  transcriptor.py   interfaz Transcriber + motor OpenAI (para sumar Whisper local: otra clase igual)
  audio.py          ffmpeg: mono + compresión, corte en silencios
  subtitulos.py     re-segmentado propio del SRT a partir de los tiempos por palabra
  proceso.py        el paso a paso: descargar → preparar → cortar → transcribir → unir
  clientes.py, ajustes.py, credenciales.py, historial.py
app/ui/         interfaz PySide6
descargador/    yt-dlp, independiente de todo lo demás (se puede copiar a otra app)
tests/          pruebas automáticas
```
