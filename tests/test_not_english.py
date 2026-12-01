"""Into English: text in another language that is written in plain letters is not "English already".

With English as the language to translate into, a selection that is English already is not sent (it would cost money
and change nothing). "English" was: two words or more, nearly all of their letters plain ones. German, Spanish,
French, Italian, Portuguese, Dutch or Indonesian without an accent in the words selected is just that, and a button
or a menu in those languages seldom has one: the user was told "the selection is English already", every time.

What is English still is: buttons, menus and sentences in English are not sent. (Where it cannot be told, the text is
sent: a request for nothing is the smaller harm, beside a user who is not given a translation.)"""
from _app import APP

import ocr_win
from ocr_win import OcrLine


def english(text):
    return ocr_win.is_english([OcrLine(0, text, (0, 0, 10, 10))])


# 1 ---- other languages in plain letters are not English
OTHER = {
    "German": ["Guten Morgen", "Datei Bearbeiten Ansicht Einstellungen", "Ich habe keine Zeit", "Bitte warten Sie einen Moment", "Speichern unter"],
    "Spanish": ["Hola como estas", "Guardar cambios", "No se pudo abrir el archivo", "Iniciar sesion para continuar"],
    "French": ["Bonjour tout le monde", "Enregistrer sous", "Voulez vous continuer", "Ouvrir le dossier"],
    "Italian": ["Buongiorno a tutti", "Salva con nome", "Impostazioni di sistema", "Apri cartella"],
    "Portuguese": ["Bom dia a todos", "Salvar como", "Abrir pasta de arquivos"],
    "Dutch": ["Goedemorgen allemaal", "Bestand opslaan als", "Instellingen wijzigen"],
    "Indonesian": ["Selamat pagi dunia", "Simpan perubahan", "Buka berkas baru"],
    # ... and phrases that share words with English: one such word in two is not enough, and the small words that
    # only the other language has ("et", "de", "het") settle it
    "sharing words with English": ["Messages et notifications", "Options de configuration", "Mode avion", "Error fatal", "No me gusta",
                                   "Open bestand", "Het is open", "Text kopieren", "Come stai", "Table des matieres"],
}
wrong = [(language, text) for language, texts in OTHER.items() for text in texts if english(text)]
assert not wrong, "taken for English already, and not translated: %r" % wrong
print("1 OK German, Spanish, French, Italian, Portuguese, Dutch and Indonesian in plain letters are not English")

# 2 ---- English is English: not sent
ENGLISH = ["Save changes", "File Edit View Help", "Your changes have been saved.", "Open folder", "Sign in to continue",
           "The quick brown fox jumps over the lazy dog", "Click here to learn more", "Add to cart", "Terms of Service", "Privacy Policy",
           "Log out", "Copy link", "No results found", "Search results for your request", "Download GitHub Desktop for Windows",
           "Are you sure you want to delete this file?", "Something went wrong. Please try again later.", "Create a new account",
           "In popup mode the translation is plain text in a window, already on the clipboard, and you can select part of it to copy."]
wrong = [text for text in ENGLISH if not english(text)]
assert not wrong, "not taken for English, and sent to be translated into English: %r" % wrong
print("2 OK buttons, menus and sentences in English are English")

# 3 ---- as before: one word alone, and text with accents, are not taken for English
for text in ("Settings", "Größe ändern", "Paramètres généraux", "¿Cómo estás hoy?"):
    assert not english(text), text
print("3 OK one word alone and text with accents are not taken for English, as before")
print("ALL OK")
