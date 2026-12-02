# Metaphrasis: Schnellstart

[English (vollständige Anleitung)](../README.md) · [简体中文 (vollständige Anleitung)](../README.zh-CN.md)

Metaphrasis ist ein kleines Werkzeug für Windows 10 / 11.

- Text auf dem Bildschirm, den Sie nicht lesen können: Ziehen Sie mit der Maus einen Rahmen darum, und er wird an Ort und Stelle übersetzt.
- Etwas, das Sie gerade geschrieben haben: Drücken Sie eine Tastenkombination, und es steht in der Sprache Ihres Gegenübers da.

Es arbeitet mit Ihrem eigenen KI-API-Schlüssel, von jeder Sprache in jede Sprache.

## In drei Schritten starten

1. **Herunterladen.** Laden Sie `Metaphrasis-<Version>-win64.zip` unter [Releases](../../../releases/latest) herunter, entpacken Sie die Datei an einen beliebigen Ort und doppelklicken Sie auf `start.bat`. Es wird nichts installiert; zum Entfernen genügt es, den Ordner zu löschen. Unten rechts auf dem Bildschirm erscheint ein kleines Symbol.
2. **Schlüssel eingeben.** Klicken Sie mit der rechten Maustaste auf dieses Symbol, öffnen Sie **API provider**, klicken Sie auf den KI-Anbieter, den Sie nutzen, und fügen Sie dessen Schlüssel ein.
3. **Benutzen.**
   - **Alt + ~**: Ziehen Sie mit der Maus einen Rahmen um den Text, den Sie nicht lesen können.
   - **Alt + 1**: Schreiben Sie Ihre Nachricht in Ihrer Sprache in ein Eingabefeld und drücken Sie dann diese Tasten.

## Sprachen wählen

Klicken Sie mit der rechten Maustaste auf das Symbol. **Target language**: die Sprache, in die Text auf dem Bildschirm übersetzt wird (anfangs Englisch; wählen Sie **Deutsch**). **Convert typed text to**: die Sprache, in die Ihre Nachrichten umgewandelt werden.

## Gut zu wissen

- Auf einer US-Tastatur ist `~` die Taste unter Esc. Wenn Alt + ~ auf Ihrer Tastatur nicht reagiert, wählen Sie eine andere Kombination: Öffnen Sie `config.ini` im Ordner `app`, ändern Sie die Zeile `capture = Alt+~` unter `[hotkey]` (zum Beispiel in `capture = Ctrl+Alt+T`) und starten Sie das Programm neu.
- Die Menüs des Programms sind auf Englisch (es gibt sie außerdem auf Chinesisch, Japanisch und Koreanisch).
- Diese Seite ist nur ein Schnellstart. Modelle, Kosten, Einstellungen, Datenschutz und Fehlerbehebung finden Sie in der [vollständigen Anleitung (Englisch)](../README.md).
