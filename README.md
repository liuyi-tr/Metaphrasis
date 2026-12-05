<p align="center"><img src="docs/icon.png" width="96"></p>

# Metaphrasis

**Text on your screen that you cannot read: drag a box round it, and it turns into your language where it stands. Something you typed: press a key, and it turns into the other person's language where it stands.**

A small tool for Windows. From any language into any language, on your own AI API key.

**English** · [简体中文](README.zh-CN.md) · Quick start: [繁體中文](docs/quickstart.zh-TW.md) · [日本語](docs/quickstart.ja.md) · [한국어](docs/quickstart.ko.md) · [Français](docs/quickstart.fr.md) · [Español](docs/quickstart.es.md) · [Deutsch](docs/quickstart.de.md) · [Português](docs/quickstart.pt-BR.md)

<p align="center"><img src="docs/translate.webp" width="838"></p>

<p align="center"><img src="docs/languages.webp" width="902"></p>

<p align="center"><sub>Above: Alt + ~, a box round a part of the screen, and the translation is written where the original was. Below: one sentence turned into eight languages with Alt + 1. Each row is one real conversion, eight of them put together in one picture; one press of the key gives one language.</sub></p>

> This page describes **1.2.1**. Compared with 1.1.2 it types a conversion in line by line, takes a new user through the key and a first try of each feature with a small card at the first start, and much has changed in how a translation is laid back over the original. If something goes wrong, please open an issue.

There are plenty of translation extensions for browsers. Outside the browser, in desktop apps, chat windows, PDF readers, a paused video, I never found one I liked, and machine translation is hard to read. This fills that gap. Windows 10 / 11 only.

Each section below gives only what matters most. A line with a small triangle opens the details when you click it.

## Start in three steps

1. **Download.** Get `Metaphrasis-<version>-win64.zip` from [the latest release](../../releases/latest) (the zip is under **Assets**, at the bottom of that page), unzip it anywhere, and double-click `start.bat`. A small icon appears at the bottom right of the screen. If Windows shows "Windows protected your PC", click "More info", then "Run anyway".
2. **Enter your key.** The first time it starts, a small card takes you through it: pick the AI company you use and paste its key, then try one translation and one conversion; every step can be skipped. If you skipped it, or want to change the key later: right-click that icon, open **API provider**, click your company, and paste the key. If you have no key, or do not know what one is, read the next section.
3. **Use it.** Text you cannot read: press Alt + ~ (~ is the key below Esc) and drag a box round it. Something to send to somebody: type it in your own language in the input box, then press Alt + 1.

No Python to install, nothing on the system is touched, and deleting the folder uninstalls it.

## What a key is, and where to get one

This program cannot translate by itself. The translating is done by an AI company's model; the program takes the screenshot, sends the text over, and lays the translation back where the original was. So it needs an **API key**: a string of letters and digits that is your pass with that company. The program shows it when it asks the AI on your behalf, and the company takes what each request costs from your account.

- **It is not a chat subscription.** A monthly plan for chatting on the web or in an app cannot be used by other programs. A key is opened separately, on the company's developer platform (also called the console or the API platform), and is paid for by use, usually from a balance you top up first.
- **Getting one is much the same everywhere.** Sign up on the developer platform of the company you chose, add some credit, find the page called "API Keys", create a key, copy the string, and paste it here.
- **Which company.** The one you already use; if none, one that is easy for you to sign up with and pay. All of those under [Supported providers and models](#supported-providers-and-models) work. With a good enough computer you can also run a model on your own machine with Ollama: no key, no cost, and the text never leaves your computer.
- **What it costs.** One screen translation costs from a fraction of a cent to a few cents, depending on the model; converting what you typed costs less. See [What it costs](#what-it-costs).
- **A key is money.** Do not give it to anyone or post it anywhere. It is kept only in `config.ini` in this program's folder, and is sent nowhere but to the AI company you chose.

## Use

| Key | What it does |
|---|---|
| Alt + ~ | Select a region and translate (~ is the key below Esc) |
| Ctrl + Alt + Y | Switch between overlay and popup mode |
| Alt + 1 | Convert what you typed: the text in the input box is replaced in place by another language |
| Esc | Cancel the selection, close the result, or cancel a conversion that is under way |

Drag the box, wait for the green spinner, the translation appears in place. It stays until you press Esc or close it from the right-click menu; you can drag it around and hold Space to peek at the original. Right-click on it to copy the image, copy the text, save the image, or translate again. Everything else is in the right-click menu of the tray icon (the small icon at the bottom right of the screen).

<details>
<summary>What a translation looks like, popup mode, what is in the right-click menu (with pictures)</summary>

<p align="center"><img src="docs/english.png" width="780"></p>

In popup mode the translation is plain text in a window, already on the clipboard, and you can select part of it to copy.

<p align="center"><img src="docs/popup.png" width="480"></p>

If the selection is already in the target language, no API call is made.

The tray icon's right-click menu has: display mode, target language, convert typed text to, interface language, API provider, model, thinking effort, open the config file, open the history, start with Windows, quit. The Chinese and the English interface:

<p align="center"><img src="docs/tray.png" width="620"></p>

</details>

## Convert what you typed

It works anywhere you can type: a chat window, a search box, an input box on a web page, a document. Write in your own language, press Alt + 1, and the text in the input box is replaced in place by another language, English by default. The wording is conversational, the way a native speaker would put it in a chat, not a word-for-word translation.

<p align="center"><img src="docs/convert.webp" width="882"></p>

<p align="center"><sub>A message typed in French in a chat window, turned into English with Alt + 1. In the animation the typing of the message is sped up and the few seconds of waiting for the AI are cut short; the rest is at its real speed.</sub></p>

| You typed | After Alt + 1 |
|---|---|
| 好的，我明天再回你，今天有点忙 | Okay, I'll get back to you tomorrow, I'm a bit busy today. |
| I'll send you the file 等我回家 | I'll send you the file when I get home |
| can you tell me where is the station | Can you tell me where the station is? |
| pls check the readme.md on github, john said its wrong | Please check the readme.md on GitHub, John said it's wrong. |

- With nothing selected the whole input box is converted; with a selection, only that part.
- Text that is already in the target language is not handed back as typed: spelling, grammar, word order, capital letters and punctuation are put right. File names, paths, commands and code are left alone, letter for letter.
- Pick the language under **Convert typed text to** in the tray menu.
- Changed your mind while it is working? Press Esc: the conversion is cancelled at once and the text in the box stays as it was.
- What goes in is real text: Ctrl + Z in that program takes it back.
- Some programs do not tell Windows where their input boxes are. There it says "This is not a place you can type in" and does nothing. I have tested it in browsers (Edge and other Chromium-based windows) and in plain Windows text boxes; other programs may or may not work, and if one does not, please open an issue.

<details>
<summary>More: typed in line by line, changing the hotkey or switching the feature off, clicking elsewhere while it works, the length limit</summary>

- **Another language, another hotkey, or off.** Besides the tray menu, the language can be written as `convert_language` in `config.ini`; any language works. To change the hotkey, add a line `convert = <keys>` under `[hotkey]`; to do without the feature altogether, write `convert = off` there, and Alt + 1 stays with your other programs.
- **When you cancel with Esc.** If the program had selected the text itself, the selection is taken away again, so that typing on does not wipe your message. Once the text has started going in, it is too late.
- **Typed in line by line.** When the whole input box is converted, the result really is typed into the box, a word at a time. When the box has to grow, it grows by one line at the moment the typing reaches the end of a line, and what is above it moves up a line at a time instead of jumping all at once. When only a selection is converted, when the result is very long (well over a thousand characters), when it would have to type the beginning of a list or a block of code, or when the other program does not tell Windows where its text stands, the earlier way is used by itself: the text is replaced in one go and the typing is shown afterwards. To do without it, untick the last line under **Convert typed text to** in the tray menu, or write `convert_typing = false` in `config.ini`.
- **Undo.** For text that was typed in line by line I have not yet tried, program by program, how many presses of Ctrl + Z it takes to undo all of it.
- **Clicking elsewhere while it works.** If you click somewhere else while it is working, that is fine: once your hands have been off the keyboard for a moment, the program goes back to the input box, replaces the text, and returns you to where you were. If it cannot get back (you are busy typing somewhere else, say), or the box no longer holds what it held, it leaves the box alone, puts the result on the clipboard and tells you to paste it.
- **Length.** Up to 5,000 characters at a time.

</details>

<details>
<summary>What it touches and what it leaves alone; what happens to your clipboard</summary>

Keys are only ever sent to a place Windows confirms is a text box. The text of a web page, pictures, read-only text, checkboxes, drop-down lists and sliders are never touched, and what is in a password field is never read. Terminal windows are left alone too (the Windows console, Windows Terminal, the terminal inside VS Code): Ctrl + C and Ctrl + V mean something else there.

The text travels through the clipboard (Ctrl + C / Ctrl + V), because that is the one way every program supports. Whatever was on your clipboard before (text, a picture, copied files) is put back afterwards, and something you copy yourself while a conversion is running is left as it is. If the clipboard holds something that could not be put back (something very large, or of a kind only its own program understands), nothing is converted and you are told why. One thing is outside the program's reach: with Windows clipboard history (Win + V) switched on, the text you converted shows up in that list, because it is the other program that copies it.

</details>

## Supported providers and models

The translating is done by a large language model. All of these providers are in the tray menu; click one, paste its key, and it works. Both features, screen translation and converting what you typed, work with every one of them.

| Provider | Models |
|---|---|
| Claude (default) | Fable 5.2, Fable 5.1, Opus 5.5, Sonnet 5.5 (default for new installs), Haiku 5.5 |
| ChatGPT | gpt-6.2-sol and others |
| DeepSeek | deepseek-flash, deepseek-v4-pro and others |
| Qwen | qwen4-max and others |
| Kimi | kimi-k3.1-pro and others |
| GLM | glm-5.3-flash and others |
| Tencent Hunyuan | hy4, hy4-flash and others |
| Gemini | the Gemini 4 family and others |
| Grok | whatever your account can use |
| Ollama | the local models installed on your own machine; no key needed |
| Custom endpoint | any other endpoint that speaks the OpenAI format; just give its address |

<details>
<summary>Where the model list comes from, which models can read the screenshot, which providers have been tested</summary>

- **The model list is looked up, not built in.** Claude has a fixed list of five. For every other provider the program asks the provider itself which models your account can use, once its key is saved (a free request), and the menu lists what comes back; the names in the table are only examples from November 2026. So when a provider brings out a new model, you can pick it without waiting for this program to be updated. A model that is not in the list can be typed in by name.
- **Reading the screenshot.** Claude's models all read the screenshot directly. With the other providers it depends on the model: one that takes images gets the image; one that does not is noticed, and gets only the recognised text. With text only, Japanese and Korean won't translate, because that text comes from the Windows OCR engines for English and Chinese.
- **Thinking effort can be set for every provider**, each with its own choices. Switching to another model automatically after a safety filter refuses by mistake is something only Claude has.
- **What has been tested.** Claude and DeepSeek have been used against the real service. The others follow each company's API documentation as of November 2026 and were checked against a local stand-in. If one of them misbehaves for you, please open an issue.

</details>

How to pick a provider, enter its key, choose a model and set the effort is under [Provider, model and thinking effort](#provider-model-and-thinking-effort).

## Install

Two ways, pick one.

**A. Download and run, no Python needed**: this is the first of the [three steps](#start-in-three-steps) above. The zip carries a trimmed Python and every dependency.

<details>
<summary><b>B. You already have Python</b>: from the source, three steps</summary>

1. Python 3.11 or newer (I use 3.14). Tick "Add Python to PATH" in the installer.
2. Download the source (Code → Download ZIP), unzip, double-click `install.bat`. It sets up the dependencies, about a minute.
3. Double-click `start.bat`.

</details>

<details>
<summary>What is in the zip, the five steps of the first-start card, where the key is kept</summary>

Once the zip is unpacked, there is little else in the folder to look through: this README, its pictures in `docs`, and a folder `app` with the program itself.

Either way, the next step is the key. At the first start, while no key is filled in, a small card comes up with five steps: what the program is; picking your provider and pasting its key (most providers then list their models for you to pick one); one screen translation to try; one conversion to try; and where to find the program from then on. Every step can be skipped; once the card has been gone through or skipped it does not come again, and a hotkey pressed with no key filled in then brings up only the card for the key.

The card is not needed, and changing the key later goes the same way: right-click the tray icon, open **API provider**, click your provider and paste the key into the box that comes up. Either way the key is written to `config.ini` in the program folder (in the downloaded package that is the `app` folder) and takes effect right away, no restart. Editing `config.ini` in Notepad works too: paste the key after `api_key =`.

The default provider is Claude; the others are in the same menu.

</details>

## Provider, model and thinking effort

All three are in the tray menu, and they are set up in that order: provider first, then its key, and only then model and effort. Until the provider in use has a key, **Model** and **Thinking effort** stay greyed out.

Thinking effort is how long the model reasons before it answers: more is slower and costs more, and for a few lines of interface text the lowest setting is enough.

The keys are stored in `config.ini` as plain text. So do not zip up the whole program folder and hand it to someone: take `config.ini` out first (if you switched records on, the translation history is in that folder too).

<details>
<summary>API provider: switching to another one, entering a key, changing a key (with pictures)</summary>

<p align="center"><img src="docs/tray_api.png" width="860"></p>

A name that ends in … has no key yet. Clicking it asks for the key first, and nothing changes until you save; cancel and you are where you were. A provider that already has a key is switched to at once. **Change API key…** at the bottom replaces the key of the provider in use, which is what you want when a key expires.

<p align="center"><img src="docs/key_dialog.png" width="380"></p>

The key is shown as dots unless you tick Show, so a screenshot of the box does not give it away. Each provider keeps its own key, model and effort in `config.ini`. Switching puts the outgoing provider's settings aside and brings the incoming one's back, so a key is never sent to a company it does not belong to.

</details>

<details>
<summary>Model: typing in one that is not in the list (with a picture)</summary>

Claude has a fixed list of five. For the other providers the list is asked of the provider itself once its key is saved (a free request), so it shows what your account can actually use. If the model you want is not listed, or the list could not be fetched, click **Type a model name…** at the bottom of the Model menu and type the name into the small box that opens; no restart needed. A wrong name does no harm: the first time it is used the provider says there is no such model, and the program tells you.

<p align="center"><img src="docs/model_dialog.png" width="380"></p>

</details>

<details>
<summary>Thinking effort: the choices of each provider, and what happens when a model turns one down</summary>

Every provider has its own choices, because every API does this differently:

| Provider | Choices |
|---|---|
| Claude | Low, Medium, High, Very high, Maximum |
| ChatGPT | Default, Thinking off, Low, Medium, High, Very high, Maximum |
| DeepSeek | Default, Thinking off, Low, High, Maximum |
| Qwen | Default, Thinking off, Thinking on, Low, High, Very high |
| Kimi | Default, Low, High, Maximum |
| GLM | Default, Thinking off, Low, High, Maximum |
| Tencent Hunyuan | Default, Thinking off, Low, Medium, High |
| Gemini | Default, Minimal, Low, Medium, High, Very high |
| Grok | Default, Low, Medium, High, Very high |
| Ollama | Default, Thinking off, Low, Medium, High |

Default sends nothing and leaves it to the model. Some providers have no off switch because their current models always think. Within one provider, older and newer models do not accept the same choices:

- If you chose **Thinking off** and the model cannot stop thinking (the newest flagship models of several providers cannot), the request is sent again with that provider's lowest level. What you asked for is less thinking, not the model's own default, which is usually a lot.
- If a model turns any other level down, the request is sent again without the setting, so the translation still arrives, at that model's default.
- The same goes for the length of the answer: a model that allows less output than the program asks for (older models often do) is asked again for what it allows.

In each case the extra request (two at the very most) is only made the first time: the program remembers what that model accepts for as long as it is running, and starts there the next time.

</details>

## Languages

The source can be any language, and so can the target. Nine can be picked from the menu with a click: 简体中文, 繁體中文, English, 日本語, 한국어, Français, Español, Deutsch, Português; any other is written by name in the config file. The interface comes in English, Simplified Chinese, Traditional Chinese, Japanese and Korean.

The target language and the interface language both start out following your Windows display language, and either can be changed from the tray menu at any time.

<details>
<summary>Details: how the target language is chosen, why Chinese-to-English comes out smaller, how Japanese, Korean and others are read (with pictures)</summary>

**Target language.** `target_language` starts out as your Windows display language when that is Chinese, Japanese or Korean, and as English otherwise. Write any language there, English, 日本語, 한국어, or pick one from the tray menu; the source can be anything, including Chinese. English runs about twice as long as Chinese, so Chinese-to-English overlays come out in smaller type; popup mode doesn't have that problem.

**Interface language.** It follows Windows by default; the tray menu switches between English, Simplified Chinese, Traditional Chinese, Japanese and Korean. The explanations inside the config file come in Chinese and English and follow the interface language.

**Japanese and other languages.** Windows OCR has no Japanese pack by default and it doesn't matter: the screenshot goes to the model anyway and the model reads it. With the Japanese language pack installed the placement is more accurate; without it, placement is estimated with the Chinese engine. Same for Korean and Russian.

<p align="center"><img src="docs/japanese.png" width="640"></p>

The other direction works too. This is English to Japanese with `target_language = 日本語`; the font switches to Yu Gothic on its own:

<p align="center"><img src="docs/to_japanese.png" width="780"></p>

</details>

## What it costs

It depends on the model. The way I use it (a small part of the screen each time, the lowest thinking effort), one screen translation comes to about:

- Sonnet 5.5, the default for new installs: $0.008. It is good enough.
- Haiku 5.5, the cheapest: $0.0004.
- Fable 5.1, which I use: $0.04.

Converting what you typed sends no image and costs less: about $0.003 a time on Sonnet 5.5. Full-screen captures, long articles and higher effort cost noticeably more.

<details>
<summary>My own usage for the last 30 days, and the price on each model (with a picture)</summary>

Here is my own usage for the last 30 days, from the Claude Console, filtered to the key this tool uses:

<p align="center"><img src="docs/usage.png" width="780"></p>

875,393 input tokens, 160,926 output tokens, roughly 440 translations, almost all on Fable 5.1. The orange and green slivers are the automatic switch to another model after a refusal. How I use it: small regions only (a dialog, a chat message, a few lines of docs), `effort = low`, about 2,000 tokens sent per call (mostly the screenshot) and 400 back. At list prices, including the few days on a second key after a key rotation, the month came to about $18.

The same tokens at list prices:

| Model | Per screen translation | This month |
|---|---|---|
| Claude Fable 5.1 (what I use) | about $0.04 | about $18 |
| Claude Fable 5.2 | about $0.03 | about $14.4 |
| Claude Opus 5.5 | about $0.015 | about $7.2 |
| Claude Sonnet 5.5 (default for new installs) | about $0.008 | about $3.6 |
| Claude Haiku 5.5 | about $0.0004 | about $0.18 |

Sonnet is good enough. Full-screen captures, long articles and higher effort cost noticeably more.

Converting what you typed costs less than a screen translation because no image is sent: a little over 800 tokens go out (mostly the fixed instructions) and from a few dozen to a hundred-odd come back. At list prices:

| Model | Per conversion |
|---|---|
| Claude Fable 5.1 (what I use) | about $0.01 to $0.02 |
| Claude Fable 5.2 | about $0.01 |
| Claude Opus 5.5 | about $0.005 |
| Claude Sonnet 5.5 (default for new installs) | about $0.003 |
| Claude Haiku 5.5 | under $0.0002 |

</details>

## When a harmless screenshot is refused

AI services sometimes decline a request by mistake, most often when the screenshot is a settings page that mentions keys, passwords or permissions. It happened to me a lot, so the tool tries to get the translation of harmless text back. What a service declines in the end stays untranslated and is marked as such. In practice a selection almost never comes back empty.

<details>
<summary>How it gets the translation back</summary>

- Things that look like a key, a path or an environment variable name do not need translating, so in the text that goes along with the image they are replaced by placeholders and put back afterwards. (The image itself is sent as it is.)
- If the request is still declined, it is tried once more on another Claude model (Sonnet 5.5; other APIs skip this step), and after that as text only, without the image.
- As a last resort the text is translated four lines at a time. The lines the service still declines are marked as not translated, and the rest come through.

</details>

## Privacy, and whether files pile up

Nothing is kept by default. No log of sources and translations, no screenshots. Quit the program and the folder has gained its log (in English: the file being written and, once that has reached 1 MB, one older file kept beside it, about 2 MB in all at most); it records timings and errors, never the text you translated.

The selected region is sent as an image, exactly as it looks, to the one endpoint you configured and nowhere else; whatever is visible in the selection, a key or a password included, is seen by that provider. Converting what you typed sends the text of that one input box (the selection, or the whole box) to the endpoint you configured, at the moment you press the hotkey, and nothing else; password fields are never read.

<details>
<summary>Keeping records; details about the endpoint address, the key and the log</summary>

If you want records, there are two options under `[options]` in `config.ini`:

- `save_history = true` appends each source and translation to `翻译记录.txt`.
- `save_images = true` saves the rendered screenshot into the `保存的译文` folder, by date. Clean it out now and then, it grows.

Plain `http://` endpoints are refused unless they are on this machine or the local network. The key is read from `config.ini` only, never from an environment variable (at startup the program also clears, in its own process only, every variable whose name begins with `ANTHROPIC_`, so that a value set for another tool cannot get in). With no proxy set, the system's proxy settings are followed, the `HTTP_PROXY` kind of variable included. Keys of the common kinds are masked before they reach the history file; one of a kind the program does not know is not.

For a conversion the log records only lengths and timings. With `save_history` on, conversions are recorded as well.

</details>

## FAQ

- **Hotkey registration failed.** Another program has that combination. Change it under `[hotkey]` in `config.ini` and restart.
- **Can't connect.** If you need a proxy, set `proxy` in `config.ini`, for example `http://127.0.0.1:7890`.
- **Key expired.** Keys created in the Claude Console expire after 30 days by default, pick Never when creating one. To put in a new key, right-click the tray icon, **API provider** → **Change API key…**; no restart needed.
- **Alt + 1 says "This is not a place you can type in".** Click inside the input box first so the caret is in it, then press the key. If it still says so, that program does not tell Windows it is an input box; see [Convert what you typed](#convert-what-you-typed).
- **I do not want a conversion typed into the box a word at a time.** Right-click the tray icon and click the last line under **Convert typed text to**, so that it is no longer ticked.
- **Which version am I running?** Right-click the tray icon; it is the grey line near the bottom of the menu.
- **The program is gone.** If there is no tray icon, double-click `start.bat` again. If something else killed it, `guard.pyw` brings it back within a few seconds.

## Known issues

Laying a translation back over the original: three things are not right yet in 1.2.1, and are being worked on.

- **Centred text.** When only two lines are selected (a heading and the button under it, say), the heading's translation is set at the left. This is repaired and will be in the next version. And when a translation ends with a full-width mark such as "！" or "。", its line stands a few pixels to the left of the middle.
- **The room under a paragraph.** When a translation is much shorter than its source (five lines become two, say), some empty room is still left under the paragraph.
- **A number after a small icon.** When the icon is made of several parts, or only a single number follows it, the icon may still be erased and the number may still be written too big.

## Limitations

- OCR is the one built into Windows. Small text, decorative fonts and busy backgrounds trip it up; it is not PaddleOCR.
- Each translation takes three to eight seconds, which is how fast the model is, slower than machine translation.
- It does not follow scrolling and there is no side-by-side web page mode; it is not a replacement for immersive-translate style extensions.
- When the translation is much longer than the original, the text gets smaller or a bit cramped.
- Converting what you typed depends on the program telling Windows where its input boxes are; in programs that do not, it cannot be used.

## Files

<details>
<summary>What each file is for</summary>

```
start.bat       start (installs the environment on first run)
install.bat     reinstall the environment
guard.pyw       watchdog: starts the main program, restarts it if it dies
fanyi.py        main program: tray, hotkey, selection, display
translator.py   calls the API (Claude / OpenAI-compatible); recovering from a mistaken refusal lives here
render.py       lays the translation back over the original
gdi_text.py     draws the text with Windows' own renderer, as sharp as the text around it
ocr_win.py      Windows OCR
inputbox.py     converting what you typed: finds the input box, takes the text, puts the result back
rise.py         typing a conversion in line by line: the result put into the box a word at a time
guide.py        the guide at the first start: one small card, five steps
settings.py     config, history
i18n.py         interface strings in five languages
appicon.py      the icon, drawn in code (there is no picture file)
tools/          script that builds the portable zip
tests/          the checks the program was developed against: python tests\run_all.py (no key needed, nothing is sent); while the computer is in use, run tests\run_quiet.py, which takes the keyboard from nobody
other .py       small helpers
```

In the downloaded zip these are in the `app` folder, with the bundled Python beside them; your `config.ini`, the log and any records are written there too. Outside it there is only `start.bat`, the README and its pictures.

</details>

MIT license, change whatever you like. Issues and PRs are welcome, replies may be slow.

The name is Greek: metaphrasis.
