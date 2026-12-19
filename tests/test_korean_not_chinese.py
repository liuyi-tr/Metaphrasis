"""A page in Korean is not "Chinese already".

A picture is looked at with the engine for Chinese, to tell whether all of it is Chinese already (then nothing is
translated). That engine reads Korean as Chinese characters: 卜 for the vowel that stands in every other syllable,
匚 刁 丨 凵 and their like for the other letters. The check counted Chinese characters and found plenty: a page in
Korean with no Latin words in it was "Chinese already", and nothing of it was translated. Of nine Korean pages at
hand (2026-12-03: three made here, five made by the other conversation, a capture of a public page) seven were
taken for Chinese, one for English; only the capture, which has Latin words in it, was taken for what it is.

What the engine makes of Korean is told by those shapes: on the nine pages 24 to 35 of every hundred characters it
reads are of fourteen that real Chinese all but never uses (on eight pages of Chinese: none of them, or one
character on the page). Now:
- such a text is not Chinese (ocr_win.is_chinese_text) and is Korean (is_korean_text, Inspection.korean), and the
  picture is one in another script (is_foreign), whatever the engine for English makes of it;
- it goes the way of a script this computer may have no OCR pack for: read with the pack for Korean when that is
  installed, never with the one for Japanese; with neither, the model reads the picture;
- translated into Japanese, it is not "Japanese already".

1. what the engine for Chinese made of Korean is told from Chinese (simplified and traditional, also with the
   characters in question in it) and from English
2. with the computer's own engines: a page of Korean, a page of Chinese, a page of English
3. in the program: the page of Korean is translated, with the right pack or with none; the page of Chinese is
   left as it is, as before
4. Korean with Latin words beside it (a row of ID, PW, OS; Windows, Microsoft Store): it was told as Korean only
   with three times as many characters as Latin words, and was taken for Japanese (into Japanese: "Japanese
   already", nothing translated; read with the pack for Japanese, where that is the one installed). Now as for the
   pages of Korean above; English is what it was. Japanese, of katakana (ト is read as 卜) or with Latin words, and a
   table in Chinese with bars between its cells, are not Korean: no shape that only Korean gives is in them

No request is made: the model is stood in for. The two engines are the computer's own."""
from _app import APP

import dataclasses
import queue
import types

from PIL import Image

import fanyi
import gdi_text
import ocr_win
import settings
import translator
from ocr_win import OcrLine

# 1 ---- what the engine for Chinese reads
# (as it read three pages of Korean made for this: a help page, a dashboard on a light ground and on a dark one)
AS_READ = [
    "丿 卜 0 丨 三 三 旦 巪 閂 斜 刁 卫 科 且 LH 巪 旦 岳 三 旦 巪 卺 再 眉 L 丨 匚 卜 ， 卺 再 丿 卜 吕 己 卜 人 卜 晷 0 丨 旦 卺 舍 明 ， 0 因 号 丿 崆 卜 昌 叫 丿 | 卺 0 0 卜 早 垦 卺 舍 三 内 仓 凵 匚 卜 ， "
    "0 卜 旱 刈 2 刁 7 阳 劍 旦 匚 寻 旦 号 吕 刀 卜 利 凵 琶 凵 早 号 啩 L 卜 皇 旦 世 斜 L 卜 EI 0 世 芒 人 卜 丿 卜 孕 人 卜 晷 6 卜 人 卜 亡 早 7H 旦 岳 人 卜 世 刁 旮",
    "0 7H Q 97 · 2 ％ ． ． 台 ． 人 卜 雪 0 已 早 丕 呈 呈 二 巳 鬯 乬 6 闼 阻 ． 皇 仝 不 5 岳 马 二 h 榪 呈 彐 冲 生 仝 巫 L284 四 平 可 身 6 ％ 着 剡 舍 三 天 卜 刁 天 卜 天 卜 叫 旱 口 ， 巫 鬯 剡 号 利 40 号 号 皂 丿 卜 干 矧 旦 "
    "剋 LI 匚 卜 · 人 | 二 36 乙 0 | 昊 豇 舍 L | 匚 卜 二 0i 因 矧 世 0i 因 己 EH 合 豆 旦 早 刁 25 1 人 之 卜 3 人 之 卜 令 老 CH",
    "0 仝 不 5 岳 马 二 榪 呈 彐 冲 鬯 LI 二 7H HH 合 97 · 2 ％ ． 。 台 ． 人 卜 EI 雪 0 已 早 丕 呈 呈 二 乬 可 矧 望 皇 剋 L | 叱 仝 巫 L284 四 平 可 身 6 ％ 着 三 天 卜 刁 天 卜 天 卜 乃 早 巫 鬯 剡 号 利 40 呈 号 皂 丿 卜 干 矧 旦 "
    "36 乙 不 豇 舍 凵 匚 卜 二 0i 因 矧 0i 因 己 BH 合 豆 旦 早 刁 25 导 1 人 之 卜 3 人 之 卜 令 老 CH71 58",
    "人 卜 匚 卜 丨 刁 卜",            # (a few words of it)
]
for text in AS_READ:
    assert not ocr_win.is_chinese_text(text), "what the engine for Chinese makes of Korean is taken for Chinese: %s" % text[:60]
    assert ocr_win.is_korean_text(text), "... and is not told as Korean: %s" % text[:60]
CHINESE = [
    "你的更改已保存。关闭此窗口即可继续。如果还有问题，请随时写信给服务台，我们会在一小时内答复。",
    "设置 账户 隐私 通知 语言 帮助 退出登录 关于本软件",
    "元旦那天，吕先生一早去菜市场买了两斤萝卜，又请人占卜了一卦，说是一旦开春，生意就会好起来。",
    "你 的 更 改 已 保 存 。 关 闭 此 窗 口 即 可 继 续 。 萝 卜 三 元 一 斤",
    "您的變更已儲存。關閉此視窗即可繼續。如果還有問題，請隨時寫信給服務台，我們會在一小時內答覆。",
    "相生相剋的道理古人早已明白：水剋火，火剋金，凡事一旦過了頭，就會走向反面。",
    "感谢你与我们分享你的项目，我们已经收到并会尽快查看。 A 卜 B",     # (a letter or two beside it and one such character: Chinese still)
]
for text in CHINESE:
    assert ocr_win.is_chinese_text(text), "Chinese is no longer taken for Chinese: %s" % text
    assert not ocr_win.is_korean_text(text), "Chinese is taken for Korean: %s" % text
for text in ("Your changes have been saved. Close this window to go on.", "l | I 丨 卜 Settings and privacy for this account l 丨 卜",
             "Read 文件 now and then again", "こんにちは世界、設定を開いてください", "", "卜"):
    assert not ocr_win.is_korean_text(text), "taken for Korean: %r" % text
print("1 OK what the engine for Chinese makes of Korean is not Chinese and is Korean; Chinese, simplified and traditional, and English are what they were")

# 2 ---- with the computer's own engines
WHITE, INK = (255, 255, 255), (31, 31, 31)
KOREAN = [(40, 60, "노트북 백업하기", 26, True), (40, 110, "모든 노트북은 먼저 이 컴퓨터에 저장됩니다. 컴퓨터가 온라인일 때", 15, False),
          (40, 134, "사본이 계정으로 전송되며, 설정에서 동기화를 켜기 전에는", 15, False), (40, 158, "아무것도 전송되지 않습니다.", 15, False),
          (40, 220, "무엇을 얼마나 오래 보관하나요", 20, True), (40, 262, "노트북을 되돌리려면 기록을 열고 원하는 사본을 고르세요.", 15, False),
          (40, 286, "바꾼 사본도 함께 보관되므로 시도해도 잃는 것이 없습니다.", 15, False)]
HANS = [(40, 60, "备份你的笔记本", 26, True), (40, 110, "所有笔记本都会先保存在这台电脑上。电脑联网的时候，", 15, False),
        (40, 134, "副本会发送到你的账户；在设置里打开同步之前，", 15, False), (40, 158, "什么都不会发送。", 15, False),
        (40, 220, "保留什么，保留多久", 20, True), (40, 262, "要恢复笔记本，打开历史记录，选出想要的那一份。", 15, False),
        (40, 286, "被替换的那一份也会保留，所以试一试不会丢东西。", 15, False)]
LATIN = [(40, 60, "Backing up your notebooks", 26, True), (40, 110, "Every notebook is saved on this computer first. A copy is sent", 15, False),
         (40, 134, "to your account when the computer is online, and never", 15, False), (40, 158, "before you have turned syncing on.", 15, False)]


def drawn(texts, lang):
    return gdi_text.draw(Image.new("RGB", (700, 330), WHITE), [(x, base, text, gdi_text.font(px, bold, lang), INK) for x, base, text, px, bold in texts])


korean_page, chinese_page, english_page = drawn(KOREAN, "ko"), drawn(HANS, "zh"), drawn(LATIN, "latin")
if not ocr_win.has_language("zh"):
    print("2 (this computer has no OCR engine for Chinese: no picture is taken for Chinese here, and nothing is checked)")
else:
    insp = ocr_win.inspect(korean_page)
    read = " ".join(l.text for l in insp.lines)
    assert len(read.replace(" ", "")) >= 30, "(the engine for Chinese read next to nothing of the page of Korean: nothing is checked) %r" % read
    assert not insp.chinese, "a page of Korean is taken for Chinese; the engine for Chinese reads: %s" % read[:80]
    assert getattr(insp, "korean", False), "a page of Korean is not told as Korean; the engine for Chinese reads: %s" % read[:80]
    assert ocr_win.is_foreign(insp, ocr_win.recognize(korean_page)), "a page of Korean is not a picture in another script"
    insp = ocr_win.inspect(chinese_page)
    assert insp.chinese and not getattr(insp, "korean", False), "a page of Chinese: chinese %r, korean %r" % (insp.chinese, getattr(insp, "korean", None))
    insp = ocr_win.inspect(english_page)
    assert not insp.chinese and not getattr(insp, "korean", False) and not ocr_win.is_foreign(insp, ocr_win.recognize(english_page)), "a page of English is taken for something else"
    print("2 OK with the computer's own engines: a page of Korean is Korean and in another script, a page of Chinese is Chinese, a page of English neither")

# 3 ---- in the program
cfg = settings.load_config()


class Light:
    def place(self, crop, lines):
        pass


FROM_KOREAN_PACK = [OcrLine(0, "노트북 백업하기", (40, 36, 230, 64)), OcrLine(1, "아무것도 전송되지 않습니다.", (40, 144, 240, 162))]


def run_job(picture, packs, target="简体中文"):
    """(what the model was asked: [(lines, unreliable)], what the program reported, the engines that were asked to read)"""
    asked, read_with = [], []
    events = queue.Queue()
    job = types.SimpleNamespace(id=1, crop=picture, mode="overlay", screen_box=(0, 0, *picture.size), light=Light())
    one = types.SimpleNamespace(events=events, jobs={1: job}, scale=1.0)

    def fake_translate(cfg, image, ocr_lines, on_progress=None, cancelled=None, unreliable=False):
        asked.append((list(ocr_lines), unreliable))
        return translator.make_result(ocr_lines, [translator.Block([ocr_lines[0].id], "译文")], first_text_seconds=0.1, usage=None)

    real_read = ocr_win.recognize

    def reading(img, lang="en"):
        read_with.append(lang)
        return real_read(img, lang) if lang == "en" else [OcrLine(l.id, l.text, l.box) for l in FROM_KOREAN_PACK]   # (no pack but English's is asked for real)

    kept = translator.translate, ocr_win.recognize, ocr_win.has_language
    real_has = ocr_win.has_language
    translator.translate, ocr_win.recognize = fake_translate, reading
    ocr_win.has_language = lambda prefix: prefix in packs or (prefix == "zh" and real_has("zh"))
    try:
        fanyi.App._run_job(one, job, dataclasses.replace(cfg, target_language=target, source_language="auto", skip_chinese=True, save_history=False, save_images=False))
    finally:
        translator.translate, ocr_win.recognize, ocr_win.has_language = kept
    kinds = []
    while not events.empty():
        kinds.append(events.get_nowait()[0])
    return asked, kinds, read_with


if not ocr_win.has_language("zh"):
    print("3 (no OCR engine for Chinese here: nothing is checked)")
else:
    asked, kinds, read_with = run_job(korean_page, packs=set())
    assert kinds == ["job_done"] and len(asked) == 1, "a page of Korean is not translated: the program reported %r and asked the model %d times" % (kinds, len(asked))
    assert asked[0][1] is True and asked[0][0], "with no pack for Korean, the model is to read the picture itself: unreliable %r, %d lines" % (asked[0][1], len(asked[0][0]))
    asked, kinds, read_with = run_job(korean_page, packs={"ja"})
    assert kinds == ["job_done"] and "ja" not in read_with and asked[0][1] is True, "a page of Korean, with the pack for Japanese only: read with %r, unreliable %r" % (read_with, asked and asked[0][1])
    asked, kinds, read_with = run_job(korean_page, packs={"ko", "ja"})
    assert kinds == ["job_done"] and "ko" in read_with and "ja" not in read_with, "with the pack for Korean installed it is not used: read with %r" % (read_with,)
    assert asked[0][1] is False and [l.text for l in asked[0][0]] == [l.text for l in FROM_KOREAN_PACK], "what the pack for Korean reads is not what is handed over: %r" % (asked[0],)
    asked, kinds, read_with = run_job(korean_page, packs=set(), target="日文")
    assert kinds == ["job_done"] and len(asked) == 1, "a page of Korean, into Japanese: %r (it is not Japanese already)" % (kinds,)
    asked, kinds, read_with = run_job(chinese_page, packs=set())   # (whether it is Chinese already is the model's to say, 2026-12-19)
    assert len(asked) == 1 and asked[0][1] is False, "a page of Chinese is no longer handed over as Chinese: %r, unreliable %r" % (kinds, asked and asked[0][1])
    asked, kinds, read_with = run_job(english_page, packs=set())
    assert kinds == ["job_done"] and asked[0][1] is False, "a page of English: %r, unreliable %r" % (kinds, asked and asked[0][1])
    print("3 OK the page of Korean is translated: with the pack for Korean when it is there, never with the one for Japanese, else read by the model; Chinese and English as before")

# 4 ---- Korean with Latin words beside it
# (as the engine for Chinese read three pages made for this: two lines of Korean over a row of ID PW OS UI PC AI OK IP
# ON; an update notice with Windows, PC and Microsoft Store in it; one line of Korean over a shorter row)
WITH_LATIN = ["星 彐 旦 号 叫 斜 矧 0 CI 趔 亞 昌 öH 平 矧 ID PW OS IJI PC AI OK 甲 ON",
              "Windows 吲 0 丨 旦 号 鬯 斜 LI 匚 卜 PCS 丑 天 | 匚 卜 矧 Microsoft Sto re 垦 渊 0 恒 LI 匚 卜 ，",
              "号 6 卜 世 己 | 科 0 丨 LI 匚 卜 ID PW OS UI PC AI OK"]
for text in WITH_LATIN:
    assert ocr_win.is_korean_text(text), "Korean with Latin words beside it is not told as Korean: %s" % text
# (and as it read a page of English with bars, brackets and a row of the same letters, at 13 and 20 pixels)
for text in ("l | I 丨 卜 Settings and privacy for this account l 丨 卜",
             "Sign in | Settings | Help | About | Privacy | Terms [Cance 刂 [OKJ [ApplyJ [CloseJ [RetryJ [lgnore] IJUID: 凵 IJ-CCC-IJUIJ | CPU 12 ％ | "
             "GPIJ 3 ％ | RAM 4 GB ltem [ 1 ] | ltem [ 2 ] | ltem [ 3 ] | lll | | | 旧 | File Edit View TooIs HeIp | ID PW OS IJI PC AI OK",
             "Sign in | Settings | Help | About | Privacy | Terms [Cance 刂 [OK] [Apply] [Close] [Retry] 卩 gnore] UUID: 凵 U-CCC-UUU | CPU 12 ％ | "
             "GPU 3 ％ | RA M 4GB ltem [ 1 ] | ltem [ 2 ] | ltem [ 3 ] | 田 | 田 | | File Edit View T001s Help | ID PW OS UI PC AI OK"):
    assert not ocr_win.is_korean_text(text), "English is taken for Korean: %r" % text
# Japanese, of whose katakana ト the engine makes 卜, with Latin words or without; a table in Chinese with bars between
# its cells, read as 丨: none of them has a shape that only Korean gives. (Taken for Korean: a page of katakana since
# the shapes were counted, the others when Latin words beside Korean were let be)
for text in ("卜 、 丿 丿 只 卜 尹 丿 一 卜 丆 力 0 丿 卜 水 亻 丿 卜 日 勿 亻 冫 只 卜 尹 0 卜 、 丿 丿 八 一 涉 力 、 5 尹 力 0 丿 二 日 夕 亻 丿 b 〖 〈 凯 、 。",
             "Wi · Fi 匕 Bluetooth 0 設 定 丿 乜 、 丿 卜 Microsoft 尹 力 0 丿 卜 ℃ Wi nd ows 仁 亻 冫 亻 丿",
             "BIuetooth 匕 尹 八 亻 只 礻 、 丿 卜 丿 一 夕 匕 亻 冫 夕 一 礻 、 丿 卜 Windows Update Microsoft 丆 力 0 丿 卜",
             "名 称 丨 Name 类 型 lType 默 认 丨 Default 丨 说 明 丨 N ote"):
    assert not ocr_win.is_korean_text(text), "taken for Korean: %s" % text
ABBR = [(40, 60, "로그인 정보를 입력하세요", 20, True), (40, 110, "아이디와 비밀번호를 확인해 주세요", 15, False), (40, 150, "ID   PW   OS   UI   PC   AI   OK   IP   ON", 15, False)]
NAMES = [(40, 60, "Windows 업데이트를 설치하는 중입니다", 20, True), (40, 110, "PC를 끄지 마세요. Microsoft Store 앱도 함께 업데이트됩니다.", 15, False)]
if not ocr_win.has_language("zh"):
    print("4 (no OCR engine for Chinese here: only what it read elsewhere is checked)")
else:
    for texts in (ABBR, NAMES):
        page = drawn(texts, "ko")
        insp = ocr_win.inspect(page)
        read = " ".join(l.text for l in insp.lines)
        assert getattr(insp, "korean", False) and ocr_win.is_foreign(insp, ocr_win.recognize(page)), "a page of Korean with Latin words is not told as Korean: %s" % read
        asked, kinds, read_with = run_job(page, packs={"ja"}, target="日文")
        assert kinds == ["job_done"] and len(asked) == 1 and "ja" not in read_with, \
            "a page of Korean with Latin words, into Japanese, with the pack for Japanese only: %r, read with %r" % (kinds, read_with)
    KATAKANA = [(40, 60, "トップ  ストア  ノート  アカウント  ポイント  ログイン", 15, False), (40, 110, "ストアのトップページからアカウントにログインしてください。", 15, False)]
    LATIN_JA = [(40, 60, "Wi-Fi と Bluetooth の設定をリセット", 15, False), (40, 110, "Microsoft アカウントで Windows にサインイン", 15, False)]
    for texts in (KATAKANA, LATIN_JA):
        page = drawn(texts, "ja")
        insp = ocr_win.inspect(page)
        assert not getattr(insp, "korean", False), "a page of Japanese is taken for Korean: %s" % " ".join(l.text for l in insp.lines)
        asked, kinds, read_with = run_job(page, packs={"ja", "ko"}, target="简体中文")
        assert kinds == ["job_done"] and "ja" in read_with and "ko" not in read_with, "a page of Japanese, with both packs: read with %r" % (read_with,)
        asked, kinds, read_with = run_job(page, packs=set(), target="日文")   # (the model says whether it is Japanese already)
        assert len(asked) == 1, "a page of Japanese, into Japanese: %r" % (kinds,)
    print("4 OK Korean with Latin words beside it is Korean: into Japanese it is translated, and not read with the pack for Japanese; English is what it was; "
          "Japanese, of katakana or with Latin words, is not Korean")
print("ALL OK")
