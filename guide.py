"""The guide a new user is taken through the first time the program is opened.

One small card, five steps in a straight line: what the program is; filling in a key; one translation of a selection;
one conversion in an input box; where the program is from now on. Every step can be skipped, by its button or by the
cross, and skipping leads to the last card first, so that nobody is left without knowing where the program went. When
the last card is put away the guide is over for good (settings.mark_guide_done).

What it says names no company and recommends none: the companies are the tray menu's list, in its order, and the page
on which a company gives out its keys is offered only after the user has picked that company.

The same card, with the key alone on it, is what a user without a key gets on pressing a hotkey (only_key).

fanyi.py is the program itself when it runs, not a module that can be imported from here: what the card needs of it
(its button, its font, its colours) is handed over as `kit`."""
import ctypes
import dataclasses
import threading
import tkinter as tk
from ctypes import wintypes
from tkinter import font as tkfont
from tkinter import ttk

import i18n
import settings
import winapi
from i18n import t

# ---- what the guide says (the Simplified Chinese originals: i18n.py has each of them in the other languages)
SKIP, START, NEXT, FINISH, GOT_IT, SAVE, CANCEL = "跳过", "开始", "下一步", "完成", "知道了", "保存", "取消"
INTRO = "框一块屏幕，原地翻译。\n在输入框里打完字，按一下换成另一种语言。"
INTRO_SMALL = "花一分钟带你走一遍。"
KEY_TITLE = "先填一个 Key"
KEY_WHAT = "Key 是 AI 公司给你的一串密码，程序用它替你请 AI 翻译。要到那家公司的网站上自己开一个，费用付给那家公司，不经过本程序。"
WHICH_COMPANY = "用哪一家的"
PICK = "请选择"
OPEN_PAGE = "打开这家公司开 Key 的网页"
ADDRESS = "接口地址（以 https:// 开头，一般以 /v1 结尾）"
PASTE_KEY = "把 Key 粘贴到这里"
NO_KEY_NEEDED = "这一项是装在你自己电脑上的模型，不用 Key。"
SHOW = "显示"
ONLY_HERE = "只保存在这台电脑上。"
WHICH_MODEL = "用哪个模型"
ASKING = "正在向这家公司确认这个 Key…"
NOT_TAKEN = "这家公司不认这个 Key。看看是不是复制全了，公司有没有选对。"
NO_ANSWER = "连不上这家公司的服务器。看看网络通不通，然后再试一次。"
NO_ANSWER_LOCAL = "没连上你电脑上的那个模型程序。看看它是不是开着，然后再试一次。"
ASKING_LOCAL = "正在看你电脑上装了哪些模型…"
NO_MODELS_LOCAL = "你电脑上的那个模型程序里还没有模型。先在它里面装一个，然后再试一次。"
NO_MODELS = "这家公司没有列出能用的模型。看看这个 Key 的账户是不是已经开通了服务。"
NO_KEY = "还没有粘贴 API Key。"
BAD_KEY = "API Key 里有空格或中文字符，请检查是否粘贴完整。"
NO_ADDRESS = "还没有填写接口地址。"
KEY_SAVED = "已保存 API Key"
TRY_TRANSLATE = "试一次截图翻译"
SELECT_THIS = "按 {hotkey}，用鼠标把下面这段话框起来。"
BELOW_ESC = "（Esc 下面那个键）"
COSTS = "这一步会真的翻译一次，用掉 Key 里极少的一点额度。译文出来后按 Esc 关掉它。"
TRANSLATED = "译文出来了。按 Esc 关掉它，再点“下一步”。"
NOT_TRANSLATED = "这次没翻成。看看网络通不通，再框一次；还是不行就先点“跳过”。"
TRY_CONVERT = "试一次输入框转换"
CLICK_BOX = "在下面的框里点一下，再按 {hotkey}。里面的话可以改成你自己的。"
INTO = "换成哪种语言"
SENTENCE = "明天下午三点开会，别忘了带上周的报告。"
ALL_SET = "都好了"
THIS_FAR = "引导先到这里"
WHERE = "程序以后待在屏幕右下角、时间旁边的小图标里。看不到就点那个 ^ 小箭头。"
KEY_CAPTURE = "截图翻译　{hotkey}"
KEY_CONVERT = "输入框转换　{hotkey}"
RIGHT_CLICK = "右键那个小图标可以换语言、换 Key。"
KEY_LATER = "还没填 Key 的话，按快捷键时会请你填。右键那个小图标也可以填。"
WORDS = (SKIP, START, NEXT, FINISH, GOT_IT, SAVE, CANCEL, INTRO, INTRO_SMALL, KEY_TITLE, KEY_WHAT, WHICH_COMPANY, PICK, OPEN_PAGE, ADDRESS,
         PASTE_KEY, NO_KEY_NEEDED, SHOW, ONLY_HERE, WHICH_MODEL, ASKING, ASKING_LOCAL, NOT_TAKEN, NO_ANSWER, NO_ANSWER_LOCAL, NO_MODELS, NO_MODELS_LOCAL, NO_KEY, BAD_KEY, NO_ADDRESS, KEY_SAVED,
         TRY_TRANSLATE, SELECT_THIS, BELOW_ESC, COSTS, TRANSLATED, NOT_TRANSLATED, TRY_CONVERT, CLICK_BOX, INTO, SENTENCE, ALL_SET,
         THIS_FAR, WHERE, KEY_CAPTURE, KEY_CONVERT, RIGHT_CLICK, KEY_LATER)

# The text to select for a first translation. It has to be in another language than the one translated into, or
# there is nothing to translate; and in letters that any Windows reads well (where the pack for a language is not
# installed, a translation is put back crooked): so Latin letters, and never an accent in them.
SAMPLES = {
    "en": "The library opens at nine and closes at six. Bring your card if you want to borrow books.",
    "es": "La biblioteca abre a las nueve y cierra a las seis. Trae tu tarjeta si quieres llevarte libros.",
    "fr": "La librairie ouvre le matin et ferme le soir. Prenez votre carte pour emprunter des livres.",
}
# Of the tray's list of companies, the entries that ask for no key: a model run on the user's own computer. The tray
# switches to it without asking for one, and the card asks for none either. (It takes any key; the settings want one
# written all the same, and LOCAL_KEY is the one the tray's switch writes)
KEYLESS, LOCAL_KEY = ("ollama",), "ollama"
WIDTH = 430          # of what the card says, in pixels at 100 %
GREY, DARK, SMALL, GREEN, LINE = "#374151", "#111827", "#6B7280", "#15803D", "#D1D5DB"

user32 = ctypes.WinDLL("user32")
gdi32 = ctypes.WinDLL("gdi32")
user32.CreateWindowExW.restype = wintypes.HWND
user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wintypes.HWND, wintypes.HANDLE, wintypes.HANDLE, wintypes.LPVOID]
user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
gdi32.CreateFontW.restype = wintypes.HANDLE
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR]
gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
user32.SetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPCWSTR]
_EDIT_STYLE = 0x40000000 | 0x10000000 | 0x0004 | 0x0040   # a child, shown, of several lines, scrolling down as they are typed
_WM_SETFONT = 0x0030
_EM_SETTEXTMODE, _PLAIN_TEXT = 0x0459, 1
# The input box of step 4. Windows has two kinds. The plain one ("EDIT") does not say what is selected in it, nor
# where the lines of its text are: the program then leaves the selection it made to take the text standing for as
# long as the answer takes (it takes away only a selection it can see is its own), and lays neither its light nor
# its typing over the text. The richer one says both, as the boxes of chat programs and browsers do
try:
    ctypes.WinDLL("msftedit.dll")   # (the richer kind is this library's; loading it makes the kind known to Windows)
    _BOX = "RICHEDIT50W"
except OSError:
    _BOX = "EDIT"


def keys(label):
    """A hotkey as the cards show it: "Alt + ~", and of ~ which key that is (it is not marked ~ on every keyboard)."""
    parts = [part for part in label.split("+") if part]
    return " + ".join(parts) + (t(BELOW_ESC) if "~" in parts else "")


def sample_for(target):
    """The text to select for a first translation into `target` (a language code)."""
    return SAMPLES[next(code for code in ("en", "es", "fr") if code != target)]


class Guide:
    def __init__(self, app, kit, only_key=False):
        self.app, self.kit, self.only_key = app, kit, only_key
        self.alive, self.busy, self.skipped = True, False, False
        self.step = None
        self.company = self.models = self.model = None   # what the user has picked: a company's id; its models once it has been asked; one of them
        self.note, self._note_colour = "", kit.error
        self.link_shown = self.url_shown = self.key_shown = False
        self.sample, self.box, self.language = "", None, None
        self._font = self._check = self._note_label = self._next_button = self._models_frame = None
        self._drag = None
        self._fonts = {}
        self.company_names = [settings.company_name(cid) for cid, _, _ in settings.COMPANIES]
        self.languages = list(i18n.LANGUAGES + i18n.MORE_LANGUAGES)
        self.width = round(WIDTH * app.scale)
        win = self.win = tk.Toplevel(app.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=kit.border)
        win.option_add("*TCombobox*Listbox.font", (kit.font, 10))
        ttk.Style(win).configure("Guide.TCombobox", padding=(6, 4))
        card = tk.Frame(win, bg="white")
        card.pack(fill="both", expand=True, padx=1, pady=1)
        header = tk.Frame(card, bg="white")
        header.pack(fill="x", padx=(20, 10), pady=(12, 0))
        self._mark = tk.Label(header, bg="white")
        self._title = tk.Label(header, bg="white", fg=DARK, font=(kit.font, 11, "bold"))
        self._title.pack(side="left", pady=2)
        close = tk.Label(header, text="✕", bg="white", fg="#9CA3AF", font=(kit.font, 11), cursor="hand2", padx=8)
        close.pack(side="right")
        close.bind("<Enter>", lambda e: close.configure(fg=DARK))
        close.bind("<Leave>", lambda e: close.configure(fg="#9CA3AF"))
        close.bind("<Button-1>", lambda e: self.cross())
        self._count = tk.Label(header, bg="white", fg="#9CA3AF", font=(kit.font, 9))
        self._count.pack(side="right", padx=(0, 4))
        for widget in (header, self._title):
            widget.bind("<ButtonPress-1>", self._drag_start)
            widget.bind("<B1-Motion>", self._drag_move)
        tk.Frame(card, bg="white", width=self.width + 40, height=1).pack()   # (the card is as wide as this, whatever a step says)
        self._body = tk.Frame(card, bg="white")
        self._body.pack(fill="both", expand=True, padx=20, pady=(8, 2))
        self._bottom = tk.Frame(card, bg="white")
        self._bottom.pack(fill="x", padx=(20, 14), pady=(6, 14))
        self.key, self.url = tk.StringVar(master=win), tk.StringVar(master=win)
        self.show = tk.BooleanVar(master=win, value=False)
        self.key.trace_add("write", self._typed)
        self.url.trace_add("write", self._typed)
        win.protocol("WM_DELETE_WINDOW", self.cross)
        self._show("key" if only_key else "welcome")
        left, top, right, bottom = winapi.work_area(*winapi.cursor_pos())
        win.update_idletasks()
        win.geometry("+%d+%d" % (left + max(0, (right - left - win.winfo_reqwidth()) // 2), top + max(0, (bottom - top - round(460 * app.scale)) // 2)))
        kit.round(win)
        app.focus(win)

    # ---- the card
    def _steps(self):
        return ["welcome", "key", "translate"] + (["convert"] if self.app.labels.get("convert") else []) + ["end"]

    def _wrapped(self, text, size):
        """The text in lines no wider than the card, broken as the program breaks text everywhere else (between any
        two Chinese characters, not only at a space: left to the label, a line of Chinese ends at the last space in it)."""
        if size not in self._fonts:
            self._fonts[size] = tkfont.Font(root=self.win, family=self.kit.font, size=size)
        return self.kit.wrap(text, self._fonts[size], self.width)

    def _text(self, text, colour=GREY, size=10, pady=(0, 8), parent=None):
        label = tk.Label(parent or self._body, text=self._wrapped(text, size), bg="white", fg=colour, font=(self.kit.font, size), justify="left", anchor="w")
        label.said, label.size = text, size
        label.pack(fill="x", pady=pady)
        return label

    def _show(self, step):
        """Put a step on the card: what it says, what can be picked or typed on it, and its buttons."""
        self._end_box()
        for part in (self._body, self._bottom):
            for child in part.winfo_children():
                child.destroy()
        self.step = step
        self._note_label = self._next_button = self._models_frame = None
        self._mark.pack_forget()
        steps = self._steps()
        self._count.configure(text="" if self.only_key else "%d / %d" % (steps.index(step) + 1, len(steps)))
        title, main = getattr(self, "_" + step)()
        self._title.configure(text=title)
        self._next_button = self._button(main, self.next, primary=True)   # (the first one made stands at the right end)
        if step != "end":
            self._button(CANCEL if self.only_key else SKIP, self.skip)
        self._refresh()
        self.win.update_idletasks()

    def _button(self, text, command, primary=False):
        button = self.kit.button(self._bottom, t(text), command, primary=primary, enabled=self.can_next if primary else None)
        button.pack(side="right", padx=(6, 0) if primary else 6, pady=2)
        return button

    def _refresh(self):
        if self._next_button:
            self._next_button.refresh()

    def _say(self, note, colour=None):
        """The line at the foot of a step: what has just happened, or what is in the way."""
        self.note, self._note_colour = note, colour or self.kit.error
        if self._note_label:
            self._note_label.said = note
            self._note_label.configure(text=self._wrapped(note, self._note_label.size), fg=self._note_colour)

    def _note_line(self):
        self._note_label = self._text(self.note, self._note_colour, 9, pady=(4, 0))

    def says(self):
        """Everything the card says at this moment, as text (what is typed or picked on it is not among it)."""
        said = [self._title.cget("text")]
        todo = list(self._body.winfo_children())
        while todo:
            widget = todo.pop(0)
            if isinstance(widget, tk.Label) and widget.cget("text"):
                said.append(getattr(widget, "said", None) or widget.cget("text"))   # (as it was said, not as it is broken into lines)
            todo += widget.winfo_children()
        return said

    # ---- step 1: what the program is
    def _welcome(self):
        self._text(t(INTRO), DARK)
        self._text(t(INTRO_SMALL), SMALL, 9)
        return settings.APP_NAME, START

    # ---- step 2: the key
    def _key(self):
        self._text(t(KEY_WHAT))
        self._text(t(WHICH_COMPANY), SMALL, 9, pady=(0, 2))
        ids = [cid for cid, _, _ in settings.COMPANIES]
        picker = ttk.Combobox(self._body, state="readonly", values=self.company_names, font=(self.kit.font, 10), height=len(ids), style="Guide.TCombobox")
        picker.set(settings.company_name(self.company) if self.company else t(PICK))
        picker.bind("<<ComboboxSelected>>", lambda e: self.pick_company(ids[picker.current()]))
        picker.pack(fill="x", pady=(0, 6))
        page = settings.key_page(self.company) if self.company else None
        self.link_shown, self.url_shown = bool(page), self.company == "custom"
        if page:   # only now: the user has picked the company, the page is that company's own
            link = self._text(t(OPEN_PAGE), self.kit.accent, 9, pady=(0, 6))
            link.configure(cursor="hand2")
            link.bind("<Button-1>", lambda e: self.open_page())
        if self.url_shown:
            self._text(t(ADDRESS), SMALL, 9, pady=(0, 2))
            self._entry(self.url)
        self.key_shown = self.company not in KEYLESS
        if self.key_shown:
            self._text(t(PASTE_KEY), SMALL, 9, pady=(0, 2))
            entry = self._entry(self.key, show="" if self.show.get() else "•")
            row = tk.Frame(self._body, bg="white")
            row.pack(fill="x")
            style = ttk.Style(self.win)
            style.configure("Guide.TCheckbutton", background="white", font=(self.kit.font, 9))
            ttk.Checkbutton(row, text=t(SHOW), variable=self.show, style="Guide.TCheckbutton", takefocus=False,
                            command=lambda: entry.configure(show="" if self.show.get() else "•")).pack(side="left")
            tk.Label(row, text=t(ONLY_HERE), bg="white", fg=SMALL, font=(self.kit.font, 9)).pack(side="left", padx=(10, 0))
        else:   # nothing to paste: said in a line, where the field for the key would be
            self._text(t(NO_KEY_NEEDED), SMALL, 9, pady=(0, 2))
        self._models_frame = tk.Frame(self._body, bg="white")
        self._models_frame.pack(fill="x")
        self._model_picker()
        self._note_line()
        return t(KEY_TITLE), SAVE if self.only_key else NEXT

    def _entry(self, variable, **more):
        """A one-line input in a thin border that turns blue while it has the keyboard."""
        box = tk.Frame(self._body, bg="white", highlightthickness=1, highlightbackground=LINE)
        field = tk.Entry(box, textvariable=variable, font=("Consolas", 10), relief="flat", bd=0, bg="white", fg=DARK, insertbackground=DARK,
                         highlightthickness=0, **more)
        field.pack(fill="x", padx=8, pady=6)
        field.bind("<FocusIn>", lambda e: box.configure(highlightbackground=self.kit.accent))
        field.bind("<FocusOut>", lambda e: box.configure(highlightbackground=LINE))
        box.pack(fill="x", pady=(0, 6))
        return field

    def _model_picker(self):
        """The company's own list of models, once it has answered with more than one: one of them is the user's to pick."""
        for child in self._models_frame.winfo_children():
            child.destroy()
        if not self.models:
            self._models_frame.configure(height=1)
            return
        tk.Label(self._models_frame, text=t(WHICH_MODEL), bg="white", fg=SMALL, font=(self.kit.font, 9), anchor="w").pack(fill="x", pady=(6, 2))
        picker = ttk.Combobox(self._models_frame, state="readonly", values=self.models, font=("Consolas", 10), height=min(12, len(self.models)),
                              style="Guide.TCombobox")
        picker.set(self.model or t(PICK))
        picker.bind("<<ComboboxSelected>>", lambda e: self.pick_model(self.models[picker.current()]))
        picker.pack(fill="x")

    def pick_company(self, company):
        self.company, self.models, self.model = company, None, None
        self.note = ""
        self._show("key")

    def pick_model(self, model):
        self.model = model
        self._refresh()

    def open_page(self):
        page = settings.key_page(self.company) if self.company else None
        if page:
            self.app.open_file(page)

    def _typed(self, *_):
        """The key or the address is being typed: a remark about the one that was there goes, and so does the list of
        models that was asked for with it."""
        if self.step == "key":
            if self.models is not None:
                self.models = self.model = None
                self._model_picker()
            self._say("")
            self._refresh()

    def _key_next(self):
        company, key, url = self.company, self.key.get().strip(), self.url.get().strip().rstrip("/")
        if company in KEYLESS:   # (whatever was typed for another company before this one was picked is not its key)
            key = LOCAL_KEY
        problem = None
        if company == "custom":
            problem = settings.url_problem(url) if url else t(NO_ADDRESS)
        if not problem and not key:
            problem = t(NO_KEY)
        elif not problem and any(c.isspace() or not c.isascii() for c in key):
            problem = t(BAD_KEY)
        if problem:
            return self._say(problem)
        try:
            if self.models and self.model:   # the company has taken the key and listed its models: the one picked is noted
                # (in the settings of that company: another may have been put in use from the tray meanwhile, and its
                # settings would have been given a model it has not got. The card's company is put in use again)
                settings.switch_company(company, api_key=key, base_url=url if company == "custom" else None)
                settings.set_api_value("model", self.model)
                self.app._reload()
                return self._key_done()
            settings.switch_company(company, api_key=key, base_url=url if company == "custom" else None)
        except OSError as e:
            return self._say(t("打不开 {path}：{e}", path=settings.CONFIG_PATH, e=e))
        self.app.models.pop(company, None)
        self.app._reload()
        cfg = self.app.cfg
        if cfg.provider == "claude":   # its models are listed in the program, and one of them is set: nothing to ask
            return self._key_done()
        self.busy = True
        self._say(t(ASKING_LOCAL if company in KEYLESS else ASKING), SMALL)
        self._refresh()

        def ask():   # which models the company has: a request that costs nothing, and that tells whether it takes the key
            try:
                import translator
                answer = translator.list_models(cfg)
            except Exception as e:
                answer = e
            self.app.events.put(("call", lambda: self._asked(company, answer)))
        threading.Thread(target=ask, name="guide-models", daemon=True).start()

    def _asked(self, company, answer):
        if not self.alive or self.step != "key" or company != self.company:
            return
        self.busy = False
        if isinstance(answer, Exception):
            if company in KEYLESS:   # no company, no server of one, no key: what does not answer is a program on this computer
                self._say(t(NO_ANSWER_LOCAL))
            else:
                # (only a refusal of the key is a key not taken: a server that cannot be reached, a system proxy that
                # cannot be used, an address with nothing there are not, though config.ini is where they are put right)
                self._say(t(NOT_TAKEN) if getattr(answer, "key_refused", False) else t(NO_ANSWER))
            return self._refresh()
        self.app.models[company] = list(answer)   # the tray's list of models, without asking a second time
        if not answer:
            self._say(t(NO_MODELS_LOCAL if company in KEYLESS else NO_MODELS))
            return self._refresh()
        self._say("")
        if self.app.cfg.model in answer:
            return self._key_done()
        if len(answer) == 1:
            settings.set_api_value("model", answer[0])
            self.app._reload()
            return self._key_done()
        self.models, self.model = list(answer), None
        self._model_picker()
        self._refresh()
        self.win.update_idletasks()

    def _key_done(self):
        self.note = ""
        if self.only_key:
            self.app.toast(t(KEY_SAVED))
            return self.close()
        self._show("translate")

    def need_key(self):
        """A hotkey was pressed and there is no key yet: the guide goes on to the card for it."""
        if self.alive and self.step == "welcome":
            self._show("key")
        if self.alive:
            self.app.focus(self.win)

    # ---- step 3: one translation
    def _translate(self):
        self._text(t(SELECT_THIS, hotkey=keys(self.app.labels.get("capture", ""))), DARK)
        self.sample = sample_for(settings.lang_code(self.app.cfg.target_language))
        frame = tk.Frame(self._body, bg="white", highlightthickness=1, highlightbackground=LINE)
        frame.pack(fill="x", pady=(0, 8))
        tk.Label(frame, text=self.sample, bg="white", fg=DARK, font=(self.kit.font, 12), justify="left", anchor="w",
                 wraplength=self.width - 28).pack(fill="x", padx=14, pady=12)
        self._text(t(COSTS), SMALL, 9, pady=(0, 0))
        self._note_line()
        return t(TRY_TRANSLATE), NEXT

    def translated(self):
        """A translation has come out while this step is up."""
        if self.alive and self.step == "translate":
            self._say(t(TRANSLATED), GREEN)

    def failed(self, key_at_fault):
        """A translation could not be made while this step is up. True: the card says so itself, in plain words (and
        goes back to the key when the key is what the company did not take); no other window is to say it."""
        if not self.alive or self.step != "translate":
            return False
        if key_at_fault:
            self.models = self.model = None
            self.note, self._note_colour = t(NOT_TAKEN), self.kit.error
            self._show("key")
        else:
            self._say(t(NOT_TRANSLATED))
        return True

    # ---- step 4: one conversion
    def _convert(self):
        self._text(t(CLICK_BOX, hotkey=keys(self.app.labels.get("convert", ""))), DARK)
        self._text(t(INTO), SMALL, 9, pady=(0, 2))
        codes = [code for code, _ in self.languages]
        set_to = settings.lang_code(self.app.cfg.convert_language)
        # (the sentence in the box is in the interface's language: converted into that same language it would come
        # back as it went in, and show nothing. Then no language is shown as picked)
        self.language = set_to if set_to in codes and set_to != i18n.current() else None
        picker = ttk.Combobox(self._body, state="readonly", values=[name for _, name in self.languages], font=(self.kit.font, 10), height=len(codes),
                              style="Guide.TCombobox")
        picker.set(i18n.NAMES[self.language] if self.language else t(PICK))
        picker.bind("<<ComboboxSelected>>", lambda e: self.pick_language(codes[picker.current()]))
        picker.pack(fill="x", pady=(0, 8))
        frame = tk.Frame(self._body, bg="white", highlightthickness=1, highlightbackground=LINE, width=self.width, height=round(84 * self.app.scale))
        frame.pack(fill="x", pady=(0, 4))
        frame.pack_propagate(False)
        self.win.update_idletasks()
        # An input box of Windows' own, not the interface library's text widget: the program takes only the first for
        # a place where text can be typed (as it does in any other program), and the rules by which it tells are not
        # loosened for its own card. (Which of Windows' two kinds, and why: see _BOX)
        pad = round(8 * self.app.scale)
        self.box = user32.CreateWindowExW(0, _BOX, "", _EDIT_STYLE, pad, pad, max(10, frame.winfo_width() - 2 * pad - 2),
                                          max(10, frame.winfo_height() - 2 * pad - 2), frame.winfo_id(), None, None, None)
        self._font = gdi32.CreateFontW(-round(15 * self.app.scale), 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, self.kit.font)
        if self.box:
            if _BOX != "EDIT":
                # plain text only, to be said while the box is empty: every script is then shown at one size (left
                # to itself this kind of box makes some scripts bigger and some smaller), and nothing pasted brings
                # a look of its own along
                user32.SendMessageW(self.box, _EM_SETTEXTMODE, _PLAIN_TEXT, 0)
            if self._font:
                user32.SendMessageW(self.box, _WM_SETFONT, self._font, 1)
            user32.SetWindowTextW(self.box, t(SENTENCE))
        return t(TRY_CONVERT), NEXT

    def pick_language(self, code):
        self.language = code
        self.app.set_convert_language(code)

    def box_text(self):
        if not self.box:
            return ""
        text = ctypes.create_unicode_buffer(user32.GetWindowTextLengthW(self.box) + 1)
        user32.GetWindowTextW(self.box, text, len(text))
        return text.value

    def _end_box(self):
        """The input box of step 4 goes with its step (Windows takes it away with the frame it is in); its font is ours to give back."""
        self.box = None
        if self._font:
            gdi32.DeleteObject(self._font)
            self._font = None

    # ---- step 5: where the program is from now on
    def _end(self):
        if not self.skipped:
            self._check = _green_check(self.win, self.app.scale)
            self._mark.configure(image=self._check)
            self._mark.pack(side="left", padx=(0, 8), before=self._title)
        self._text(t(WHERE), DARK)
        self._text(t(KEY_CAPTURE, hotkey=keys(self.app.labels.get("capture", ""))), DARK, pady=(0, 2))
        if self.app.labels.get("convert"):
            self._text(t(KEY_CONVERT, hotkey=keys(self.app.labels["convert"])), DARK, pady=(0, 2))
        no_key = self.skipped and settings.api_key_problem(self.app.cfg)
        self._text(t(KEY_LATER if no_key else RIGHT_CLICK), SMALL, 9, pady=(8, 0))
        return t(THIS_FAR if self.skipped else ALL_SET), GOT_IT if self.skipped else FINISH

    # ---- going on, skipping, ending
    def can_next(self):
        if self.busy:
            return False
        if self.step != "key":
            return True
        return bool(self.company and (self.company in KEYLESS or self.key.get().strip()) and (self.company != "custom" or self.url.get().strip())
                    and (not self.models or self.model))

    def next(self):
        if not self.alive or not self.can_next():
            return
        if self.step == "key":
            return self._key_next()
        if self.step == "end":
            return self.close(done=True)
        steps = self._steps()
        self._show(steps[steps.index(self.step) + 1])

    def skip(self):
        """Skipped, by the button or the cross: the last card comes first, then the guide is over."""
        if not self.alive:
            return
        if self.only_key:
            return self.close()
        if self.step == "end":
            return self.close(done=True)
        self.busy, self.skipped = False, True
        self._show("end")

    cross = skip

    def close(self, done=False):
        if not self.alive:
            return
        self.alive = False
        self._end_box()
        self.win.destroy()
        if self.app.guide is self:
            self.app.guide = None
        if done:
            try:
                settings.mark_guide_done()
                self.app.cfg = dataclasses.replace(self.app.cfg, guide_done=True)
            except OSError:
                pass   # (it will come once more at the next start, and can be skipped there)

    def _drag_start(self, e):
        self._drag = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _drag_move(self, e):
        if self._drag:
            self.win.geometry("+%d+%d" % (e.x_root - self._drag[0], e.y_root - self._drag[1]))


def _green_check(master, scale):
    """A green disc with a white tick in it, for the card that says all is done."""
    from PIL import Image, ImageDraw, ImageTk
    size, ss = round(20 * scale), 4
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    draw = ImageDraw.Draw(big)
    draw.ellipse((0, 0, size * ss - 1, size * ss - 1), fill=(34, 197, 94, 255))
    points = [(0.27, 0.53), (0.44, 0.69), (0.74, 0.35)]
    draw.line([(x * size * ss, y * size * ss) for x, y in points], fill=(255, 255, 255, 255), width=round(0.11 * size * ss), joint="curve")
    return ImageTk.PhotoImage(big.resize((size, size), Image.LANCZOS), master=master)
