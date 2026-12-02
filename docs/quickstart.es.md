# Metaphrasis: inicio rápido

[English (guía completa)](../README.md) · [简体中文 (guía completa)](../README.zh-CN.md)

Metaphrasis es una pequeña herramienta para Windows 10 / 11.

- Un texto en pantalla que no entiendes: rodéalo con el ratón y se traduce ahí mismo.
- Algo que acabas de escribir: pulsa una tecla y pasa al idioma de la otra persona.

Funciona con tu propia clave de API de IA, de cualquier idioma a cualquier idioma.

## Empezar en tres pasos

1. **Descargar.** Baja `Metaphrasis-<versión>-win64.zip` desde [Releases](../../../releases/latest), descomprímelo donde quieras y haz doble clic en `start.bat`. No se instala nada; para quitarlo basta con borrar la carpeta. Aparece un pequeño icono abajo a la derecha de la pantalla.
2. **Poner la clave.** Haz clic derecho en ese icono, abre **API provider**, haz clic en la empresa de IA que usas y pega su clave.
3. **Usarlo.**
   - **Alt + ~**: rodea con el ratón el texto que no entiendes.
   - **Alt + 1**: escribe tu mensaje en tu idioma en un cuadro de texto y luego púlsalo.

## Elegir los idiomas

Haz clic derecho en el icono. **Target language**: el idioma al que se traduce el texto de la pantalla (al principio es inglés; elige **Español**). **Convert typed text to**: el idioma al que se convierten tus mensajes.

## Conviene saber

- En un teclado estadounidense, `~` es la tecla que está debajo de Esc. Si Alt + ~ no responde en tu teclado, elige otra combinación: abre `config.ini` en la carpeta `app`, cambia la línea `capture = Alt+~` que está bajo `[hotkey]` (por ejemplo, por `capture = Ctrl+Alt+T`) y reinicia el programa.
- Los menús del programa están en inglés (también existen en chino, japonés y coreano).
- Esta página es solo un inicio rápido. Modelos, costes, ajustes, privacidad y solución de problemas: consulta la [guía completa (en inglés)](../README.md).
