"""Interface language: every user-facing string goes through t(). Keys are the Simplified Chinese originals; returned unchanged when the current language is Chinese or no translation exists.

Supported: 简体中文, 繁體中文, English, 日本語, 한국어. Logs are English; config comments come in Chinese and English (settings.py).
"""
import ctypes

LANGUAGES = [("zh", "简体中文"), ("zh-tw", "繁體中文"), ("en", "English"), ("ja", "日本語"), ("ko", "한국어")]
# ... and languages a text can be translated or converted into besides: the interface is not in these
MORE_LANGUAGES = [("fr", "Français"), ("es", "Español"), ("de", "Deutsch"), ("pt", "Português")]
CODES = [code for code, _ in LANGUAGES]
NAMES = dict(LANGUAGES + MORE_LANGUAGES)
_current = "zh"


def system_language():
    """Code for the Windows display language; unsupported languages (German, French, ...) get English."""
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except Exception:
        return "en"
    primary, sub = langid & 0x3FF, langid >> 10
    if primary == 0x04:  # Chinese: 0x0404 Taiwan, 0x0C04 Hong Kong, 0x1404 Macau -> Traditional; 0x0804 mainland, 0x1004 Singapore -> Simplified
        return "zh-tw" if sub in (0x01, 0x03, 0x05) else "zh"
    return {0x09: "en", 0x11: "ja", 0x12: "ko"}.get(primary, "en")


def resolve(name):
    """Interface language as written in config.ini (auto or a language name) -> code."""
    import settings
    name = (name or "").strip()
    if not name or name.lower() == "auto":
        return system_language()
    code = settings.lang_code(name)
    return code if code in CODES else system_language()


def set_language(code):
    global _current
    _current = code if code in CODES else "zh"


def current():
    return _current


def t(text, **kw):
    """Text in the current language. {placeholders} are filled from keyword arguments."""
    s = text if _current == "zh" else STRINGS.get(text, {}).get(_current, text)
    return s.format(**kw) if kw else s


STRINGS = {
    # ---------- app name, tray ----------
    "截图翻译    {hotkey}":{"zh-tw": "截圖翻譯    {hotkey}", "en": "Translate selection    {hotkey}", "ja": "範囲を選んで翻訳    {hotkey}", "ko": "영역 선택 번역    {hotkey}"},
    "Metaphrasis · 截图翻译 {hotkey}": {"zh-tw": "Metaphrasis · 截圖翻譯 {hotkey}", "en": "Metaphrasis · Translate selection {hotkey}", "ja": "Metaphrasis · 範囲を選んで翻訳 {hotkey}", "ko": "Metaphrasis · 영역 선택 번역 {hotkey}"},
    "已在后台运行。按 {capture} 框选翻译，{toggle} 切换显示模式。": {
        "zh-tw": "已在背景執行。按 {capture} 框選翻譯，{toggle} 切換顯示模式。",
        "en": "Running in the background. Press {capture} to select and translate, {toggle} to switch display mode.",
        "ja": "バックグラウンドで実行中です。{capture} で範囲を選んで翻訳、{toggle} で表示モードを切り替えます。",
        "ko": "백그라운드에서 실행 중입니다. {capture}로 영역을 선택해 번역하고, {toggle}로 표시 모드를 전환합니다."},
    "显示模式": {"zh-tw": "顯示模式", "en": "Display mode", "ja": "表示モード", "ko": "표시 모드"},
    "译文覆盖在原文上": {"zh-tw": "譯文覆蓋在原文上", "en": "Overlay on the original", "ja": "原文の上に重ねて表示", "ko": "원문 위에 덮어쓰기"},
    "弹窗显示文字（自动复制）": {"zh-tw": "彈窗顯示文字（自動複製）", "en": "Popup text (auto-copied)", "ja": "ポップアップで表示（自動コピー）", "ko": "팝업으로 표시(자동 복사)"},
    "切换快捷键：{hotkey}": {"zh-tw": "切換快捷鍵：{hotkey}", "en": "Toggle hotkey: {hotkey}", "ja": "切り替えキー：{hotkey}", "ko": "전환 단축키: {hotkey}"},
    "译文语言": {"zh-tw": "譯文語言", "en": "Target language", "ja": "翻訳先の言語", "ko": "번역 언어"},
    "界面语言": {"zh-tw": "介面語言", "en": "Interface language", "ja": "表示言語", "ko": "인터페이스 언어"},
    "译文语言：{name}": {"zh-tw": "譯文語言：{name}", "en": "Target language: {name}", "ja": "翻訳先の言語：{name}", "ko": "번역 언어: {name}"},
    "界面语言：{name}": {"zh-tw": "介面語言：{name}", "en": "Interface language: {name}", "ja": "表示言語：{name}", "ko": "인터페이스 언어: {name}"},
    # ---------- convert the text selected in an input box ----------
    "输入框转换成": {"zh-tw": "輸入框轉換成", "en": "Convert typed text to", "ja": "入力した文章の変換先", "ko": "입력한 글 변환 언어"},
    "快捷键：{hotkey}": {"zh-tw": "快捷鍵：{hotkey}", "en": "Hotkey: {hotkey}", "ja": "ショートカット：{hotkey}", "ko": "단축키: {hotkey}"},
    "逐行打字：上面的内容跟着一行一行上移": {"zh-tw": "逐行打字：上面的內容跟著一行一行上移", "en": "Type line by line: what is above rises a line at a time",
                           "ja": "一行ずつ入力：上の内容が一行ずつ上がる", "ko": "한 줄씩 입력: 위의 내용이 한 줄씩 올라감"},
    "逐行打字已打开：转换时，输入框上面的内容会跟着打字一行一行上移": {
        "zh-tw": "逐行打字已開啟：轉換時，輸入框上面的內容會跟著打字一行一行上移",
        "en": "Line-by-line typing on: during a conversion, what is above the input box rises a line at a time with the typing",
        "ja": "一行ずつ入力をオンにしました：変換中、入力欄の上の内容が入力に合わせて一行ずつ上がります",
        "ko": "한 줄씩 입력을 켰습니다: 변환하는 동안 입력란 위의 내용이 입력에 맞춰 한 줄씩 올라갑니다"},
    "逐行打字已关闭：转换时，输入框上面的内容会先一次移到位，再显示打字": {
        "zh-tw": "逐行打字已關閉：轉換時，輸入框上面的內容會先一次移到位，再顯示打字",
        "en": "Line-by-line typing off: during a conversion, what is above the input box moves into place at once, then the typing is shown",
        "ja": "一行ずつ入力をオフにしました：変換中、入力欄の上の内容が先に一度で移動し、そのあと入力が表示されます",
        "ko": "한 줄씩 입력을 껐습니다: 변환하는 동안 입력란 위의 내용이 먼저 한 번에 이동한 뒤 입력이 표시됩니다"},
    "输入框转换成：{name}": {"zh-tw": "輸入框轉換成：{name}", "en": "Convert typed text to: {name}", "ja": "入力した文章の変換先：{name}", "ko": "입력한 글 변환 언어: {name}"},
    "密码框里的内容不会读取，没有转换": {"zh-tw": "密碼框裡的內容不會讀取，沒有轉換", "en": "Password fields are never read; nothing was converted", "ja": "パスワード欄の内容は読み取りません。変換していません", "ko": "비밀번호 입력란의 내용은 읽지 않습니다. 변환하지 않았습니다"},
    "这里不是能输入文字的地方，没有转换": {"zh-tw": "這裡不是能輸入文字的地方，沒有轉換", "en": "This is not a place you can type in; nothing was converted", "ja": "ここは文字を入力できる場所ではありません。変換していません", "ko": "여기는 글자를 입력할 수 있는 곳이 아닙니다. 변환하지 않았습니다"},
    "先选中要转换的文字，再按 {hotkey}": {"zh-tw": "先選取要轉換的文字，再按 {hotkey}", "en": "Select the text to convert first, then press {hotkey}", "ja": "変換したい文章を選択してから {hotkey} を押してください", "ko": "변환할 글을 먼저 선택한 다음 {hotkey} 를 누르세요"},
    "输入框里还没有字，没有转换": {"zh-tw": "輸入框裡還沒有字，沒有轉換", "en": "The input box is empty; nothing was converted", "ja": "入力欄に文字がありません。変換していません", "ko": "입력창에 글이 없습니다. 변환하지 않았습니다"},
    "输入框里的字太多（超过 {n} 字），请先选中要转换的那一段": {"zh-tw": "輸入框裡的字太多（超過 {n} 字），請先選取要轉換的那一段", "en": "There is too much text in the box (over {n} characters); select the part to convert first", "ja": "入力欄の文章が長すぎます（{n} 文字超）。変換したい部分を選択してください", "ko": "입력창의 글이 너무 많습니다({n}자 초과). 변환할 부분을 먼저 선택하세요"},
    "没能取到选中的文字，没有转换": {"zh-tw": "沒能取得選取的文字，沒有轉換", "en": "Could not get the selected text; nothing was converted", "ja": "選択した文章を取得できませんでした。変換していません", "ko": "선택한 글을 가져오지 못했습니다. 변환하지 않았습니다"},
    "选中的文字太长（超过 {n} 字），请分成几段转换": {"zh-tw": "選取的文字太長（超過 {n} 字），請分成幾段轉換", "en": "The selection is too long (over {n} characters); convert it in parts", "ja": "選択した文章が長すぎます（{n} 文字超）。分けて変換してください", "ko": "선택한 글이 너무 깁니다({n}자 초과). 나누어 변환하세요"},
    "正在转换成 {name}…（Esc 取消）": {"zh-tw": "正在轉換成 {name}…（Esc 取消）", "en": "Converting to {name}… (Esc to cancel)", "ja": "{name} に変換中…（Esc でキャンセル）", "ko": "{name}(으)로 변환 중… (Esc 취소)"},
    "已取消，没有转换": {"zh-tw": "已取消，沒有轉換", "en": "Cancelled; nothing was converted", "ja": "キャンセルしました。変換していません", "ko": "취소했습니다. 변환하지 않았습니다"},
    "剪贴板里现在的内容没法原样放回去，为了不弄丢它，这次没有转换": {"zh-tw": "剪貼簿裡現在的內容沒辦法原樣放回去，為了不弄丟它，這次沒有轉換", "en": "What is on the clipboard now could not be put back afterwards; to keep it safe, nothing was converted", "ja": "クリップボードの今の内容は後で元に戻せません。失わないよう、今回は変換していません", "ko": "지금 클립보드에 있는 내용은 나중에 그대로 되돌릴 수 없습니다. 잃지 않도록 이번에는 변환하지 않았습니다"},
    "转换结果": {"zh-tw": "轉換結果", "en": "Converted text", "ja": "変換結果", "ko": "변환 결과"},
    "转换好了，回到那个输入框时会自动放进去": {"zh-tw": "轉換好了，回到那個輸入框時會自動放進去", "en": "Converted. It goes in when you are back at that input box",
                                    "ja": "変換しました。その入力欄に戻ると自動で入ります", "ko": "변환했습니다. 그 입력란으로 돌아오면 자동으로 들어갑니다"},
    "没能放回原来的位置，转换结果已复制，按 Ctrl+V 粘贴": {"zh-tw": "沒能放回原來的位置，轉換結果已複製，按 Ctrl+V 貼上", "en": "Could not put it back in place; the result is on the clipboard, press Ctrl+V to paste", "ja": "元の場所に戻せませんでした。結果をコピーしました。Ctrl+V で貼り付けてください", "ko": "원래 자리에 넣지 못했습니다. 결과를 복사해 두었습니다. Ctrl+V 로 붙여넣으세요"},
    "转换时出错：{e}\n（详细信息见 运行日志.txt）": {"zh-tw": "轉換時出錯：{e}\n（詳細資訊見 运行日志.txt）", "en": "Conversion failed: {e}\n(details in 运行日志.txt)", "ja": "変換中にエラーが発生しました：{e}\n（詳細は 运行日志.txt を参照）", "ko": "변환 중 오류가 발생했습니다: {e}\n(자세한 내용은 运行日志.txt 참조)"},
    "安全过滤拒绝了这段文字（多半是误判），没有转换。": {"zh-tw": "安全過濾拒絕了這段文字（多半是誤判），沒有轉換。", "en": "The safety filter refused this text (most likely a false positive); nothing was converted.", "ja": "安全フィルターがこの文章を拒否しました（おそらく誤判定）。変換していません。", "ko": "안전 필터가 이 글을 거부했습니다(오판일 가능성이 큽니다). 변환하지 않았습니다."},
    "这段文字太长，一次转换不完，请分成几段。": {"zh-tw": "這段文字太長，一次轉換不完，請分成幾段。", "en": "This text is too long to convert in one go; split it into parts.", "ja": "文章が長すぎて一度に変換できません。分けてください。", "ko": "글이 너무 길어 한 번에 변환할 수 없습니다. 나누어 주세요."},
    # ---------- tray: API company, key, model, effort ----------
    "接口公司": {"zh-tw": "介面公司", "en": "API provider", "ja": "API プロバイダー", "ko": "API 제공업체"},
    "模型": {"zh-tw": "模型", "en": "Model", "ja": "モデル", "ko": "모델"},
    "思考强度": {"zh-tw": "思考強度", "en": "Thinking effort", "ja": "思考の深さ", "ko": "사고 강도"},
    "自定义接口": {"zh-tw": "自訂介面", "en": "Custom endpoint", "ja": "カスタムエンドポイント", "ko": "사용자 지정 엔드포인트"},
    "更换 API Key…": {"zh-tw": "更換 API Key…", "en": "Change API key…", "ja": "API キーを変更…", "ko": "API 키 변경…"},
    "接口公司：{name}": {"zh-tw": "介面公司：{name}", "en": "API provider: {name}", "ja": "API プロバイダー：{name}", "ko": "API 제공업체: {name}"},
    "模型：{name}": {"zh-tw": "模型：{name}", "en": "Model: {name}", "ja": "モデル：{name}", "ko": "모델: {name}"},
    "思考强度：{name}": {"zh-tw": "思考強度：{name}", "en": "Thinking effort: {name}", "ja": "思考の深さ：{name}", "ko": "사고 강도: {name}"},
    "默认": {"zh-tw": "預設", "en": "Default", "ja": "既定", "ko": "기본값"},
    "关闭思考": {"zh-tw": "關閉思考", "en": "Thinking off", "ja": "思考オフ", "ko": "사고 끄기"},
    "开启思考": {"zh-tw": "開啟思考", "en": "Thinking on", "ja": "思考オン", "ko": "사고 켜기"},
    "极低": {"zh-tw": "極低", "en": "Minimal", "ja": "最小", "ko": "최소"},
    "低": {"zh-tw": "低", "en": "Low", "ja": "低", "ko": "낮음"},
    "中": {"zh-tw": "中", "en": "Medium", "ja": "中", "ko": "중간"},
    "高": {"zh-tw": "高", "en": "High", "ja": "高", "ko": "높음"},
    "很高": {"zh-tw": "很高", "en": "Very high", "ja": "とても高い", "ko": "매우 높음"},
    "最高": {"zh-tw": "最高", "en": "Maximum", "ja": "最高", "ko": "최고"},
    "正在获取模型列表…": {"zh-tw": "正在取得模型清單…", "en": "Loading the model list…", "ja": "モデル一覧を取得中…", "ko": "모델 목록을 불러오는 중…"},
    "获取模型列表失败，点这里重试": {"zh-tw": "取得模型清單失敗，點這裡重試", "en": "Could not load the model list; click to retry", "ja": "モデル一覧を取得できませんでした。クリックで再試行", "ko": "모델 목록을 불러오지 못했습니다. 클릭하여 다시 시도"},
    "刷新模型列表": {"zh-tw": "重新整理模型清單", "en": "Refresh the model list", "ja": "モデル一覧を更新", "ko": "모델 목록 새로 고침"},
    "手动填写模型名…": {"zh-tw": "手動填寫模型名稱…", "en": "Type a model name…", "ja": "モデル名を手入力…", "ko": "모델 이름 직접 입력…"},
    "手动填写模型名 · {name}": {"zh-tw": "手動填寫模型名稱 · {name}", "en": "Type a model name · {name}", "ja": "モデル名を手入力 · {name}", "ko": "모델 이름 직접 입력 · {name}"},
    "模型名的写法要和这家公司文档里的完全一样，\n大小写和横线都不能错。": {
        "zh-tw": "模型名稱的寫法要和這家公司文件裡的完全一樣，\n大小寫和橫線都不能錯。",
        "en": "Type the model's name exactly as the provider's documentation writes it, capitals and hyphens included.",
        "ja": "モデル名は、提供元のドキュメントの表記どおりに入力してください。大文字・小文字、ハイフンも同じにします。",
        "ko": "모델 이름은 제공사 문서에 적힌 그대로 입력하세요. 대소문자와 하이픈까지 똑같아야 합니다."},
    "还没有填写模型名。": {"zh-tw": "還沒有填寫模型名稱。", "en": "No model name typed yet.", "ja": "モデル名がまだ入力されていません。", "ko": "아직 모델 이름을 입력하지 않았습니다."},
    "模型名里有空格或中文字符，请照文档里的写法填。": {
        "zh-tw": "模型名稱裡有空格或中文字元，請照文件裡的寫法填。",
        "en": "The name has a space or a non-Latin character in it; type it as the documentation writes it.",
        "ja": "モデル名に空白または全角文字が含まれています。ドキュメントの表記どおりに入力してください。",
        "ko": "모델 이름에 공백이나 한글·한자가 들어 있습니다. 문서에 적힌 그대로 입력하세요."},
    "Claude 的模型名都以 claude- 开头，例如 claude-sonnet-5-5。": {
        "zh-tw": "Claude 的模型名稱都以 claude- 開頭，例如 claude-sonnet-5-5。",
        "en": "Claude model names all start with claude-, for example claude-sonnet-5-5.",
        "ja": "Claude のモデル名はすべて claude- で始まります（例：claude-sonnet-5-5）。",
        "ko": "Claude 모델 이름은 모두 claude-로 시작합니다. 예: claude-sonnet-5-5."},
    "请在托盘菜单的“模型”里选一个模型": {"zh-tw": "請在系統匣選單的「模型」裡選一個模型", "en": "Now pick a model under “Model” in the tray menu", "ja": "トレイメニューの「モデル」からモデルを選んでください", "ko": "트레이 메뉴의 “모델”에서 모델을 선택하세요"},
    "已保存 API Key": {"zh-tw": "已儲存 API Key", "en": "API key saved", "ja": "API キーを保存しました", "ko": "API 키를 저장했습니다"},
    "添加 API Key · {name}": {"zh-tw": "新增 API Key · {name}", "en": "Add API key · {name}", "ja": "API キーを追加 · {name}", "ko": "API 키 추가 · {name}"},
    "更换 API Key · {name}": {"zh-tw": "更換 API Key · {name}", "en": "Change API key · {name}", "ja": "API キーを変更 · {name}", "ko": "API 키 변경 · {name}"},
    "把 {name} 的 API Key 粘贴到下面。\n它只保存在这台电脑的 config.ini 里。": {
        "zh-tw": "把 {name} 的 API Key 貼到下面。\n它只儲存在這台電腦的 config.ini 裡。",
        "en": "Paste your {name} API key below.\nIt is stored only in config.ini on this computer.",
        "ja": "{name} の API キーを下に貼り付けてください。\nこのパソコンの config.ini にのみ保存されます。",
        "ko": "{name} API 키를 아래에 붙여넣으세요.\n이 컴퓨터의 config.ini에만 저장됩니다."},
    "通义千问 (Qwen)": {"zh-tw": "通義千問 (Qwen)", "en": "Qwen", "ja": "Qwen", "ko": "Qwen"},
    "智谱 (GLM)": {"zh-tw": "智譜 (GLM)", "en": "Zhipu GLM", "ja": "Zhipu GLM", "ko": "Zhipu GLM"},
    "腾讯混元 (Hunyuan)": {"zh-tw": "騰訊混元 (Hunyuan)", "en": "Tencent Hunyuan", "ja": "Tencent Hunyuan", "ko": "Tencent Hunyuan"},
    "接口地址（以 https:// 开头，一般以 /v1 结尾）": {"zh-tw": "介面位址（以 https:// 開頭，通常以 /v1 結尾）", "en": "Endpoint address (starts with https://, usually ends in /v1)", "ja": "エンドポイントのアドレス（https:// で始まり、通常は /v1 で終わる）", "ko": "엔드포인트 주소(https://로 시작, 보통 /v1로 끝남)"},
    "显示": {"zh-tw": "顯示", "en": "Show", "ja": "表示", "ko": "표시"},
    "保存": {"zh-tw": "儲存", "en": "Save", "ja": "保存", "ko": "저장"},
    "取消": {"zh-tw": "取消", "en": "Cancel", "ja": "キャンセル", "ko": "취소"},
    "还没有粘贴 API Key。": {"zh-tw": "還沒有貼上 API Key。", "en": "No API key pasted yet.", "ja": "API キーがまだ貼り付けられていません。", "ko": "아직 API 키를 붙여넣지 않았습니다."},
    "API Key 里有空格或中文字符，请检查是否粘贴完整。": {"zh-tw": "API Key 裡有空格或中文字元，請檢查是否貼上完整。", "en": "The API key contains spaces or non-ASCII characters; check that it was pasted completely.", "ja": "API キーに空白や全角文字が含まれています。正しく貼り付けられたか確認してください。", "ko": "API 키에 공백이나 한글·한자가 들어 있습니다. 제대로 붙여넣었는지 확인하세요."},
    "还没有填写接口地址。": {"zh-tw": "還沒有填寫介面位址。", "en": "No endpoint address entered yet.", "ja": "エンドポイントのアドレスがまだ入力されていません。", "ko": "아직 엔드포인트 주소를 입력하지 않았습니다."},
    "还没有选择模型。\n\n请右键托盘图标，在“模型”里选一个；列表里没有的，点最下面的“手动填写模型名…”。": {
        "zh-tw": "還沒有選擇模型。\n\n請在系統匣圖示上按右鍵，在「模型」裡選一個；清單裡沒有的，點最下面的「手動填寫模型名稱…」。",
        "en": "No model chosen yet.\n\nRight-click the tray icon and pick one under “Model”; if yours is not listed, click “Type a model name…” at the bottom.",
        "ja": "モデルがまだ選ばれていません。\n\nトレイアイコンを右クリックし、「モデル」から選んでください。一覧にない場合は、いちばん下の「モデル名を手入力…」を選びます。",
        "ko": "아직 모델을 선택하지 않았습니다.\n\n트레이 아이콘을 마우스 오른쪽 버튼으로 클릭하고 “모델”에서 선택하세요. 목록에 없으면 맨 아래의 “모델 이름 직접 입력…”을 누르세요."},
    "打开配置文件（API Key、模型）": {"zh-tw": "開啟設定檔（API Key、模型）", "en": "Open config file (API key, model)", "ja": "設定ファイルを開く（API キー・モデル）", "ko": "설정 파일 열기(API 키, 모델)"},
    "打开翻译记录": {"zh-tw": "開啟翻譯記錄", "en": "Open translation history", "ja": "翻訳履歴を開く", "ko": "번역 기록 열기"},
    "打开工具所在文件夹": {"zh-tw": "開啟工具所在資料夾", "en": "Open program folder", "ja": "プログラムのフォルダーを開く", "ko": "프로그램 폴더 열기"},
    "版本 {version}": {"zh-tw": "版本 {version}", "en": "Version {version}", "ja": "バージョン {version}", "ko": "버전 {version}"},
    "开机自动启动": {"zh-tw": "開機自動啟動", "en": "Start with Windows", "ja": "Windows 起動時に実行", "ko": "Windows 시작 시 실행"},
    "退出": {"zh-tw": "結束", "en": "Quit", "ja": "終了", "ko": "종료"},
    "还没有翻译记录": {"zh-tw": "還沒有翻譯記錄", "en": "No translation history yet", "ja": "翻訳履歴はまだありません", "ko": "아직 번역 기록이 없습니다"},
    "已关闭开机自动启动": {"zh-tw": "已關閉開機自動啟動", "en": "Start with Windows turned off", "ja": "Windows 起動時の実行をオフにしました", "ko": "Windows 시작 시 실행을 껐습니다"},
    "已开启开机自动启动": {"zh-tw": "已開啟開機自動啟動", "en": "Start with Windows turned on", "ja": "Windows 起動時の実行をオンにしました", "ko": "Windows 시작 시 실행을 켰습니다"},
    "设置开机自动启动失败：{e}": {"zh-tw": "設定開機自動啟動失敗：{e}", "en": "Could not change the startup setting: {e}", "ja": "Windows 起動時の実行を設定できませんでした：{e}", "ko": "시작 프로그램 설정에 실패했습니다: {e}"},
    "显示模式：弹窗显示文字（自动复制到剪贴板）": {"zh-tw": "顯示模式：彈窗顯示文字（自動複製到剪貼簿）", "en": "Display mode: popup text (auto-copied to clipboard)", "ja": "表示モード：ポップアップで表示（クリップボードに自動コピー）", "ko": "표시 모드: 팝업 텍스트(클립보드에 자동 복사)"},
    "显示模式：译文覆盖在原文上": {"zh-tw": "顯示模式：譯文覆蓋在原文上", "en": "Display mode: overlay on the original", "ja": "表示モード：原文の上に重ねて表示", "ko": "표시 모드: 원문 위에 덮어쓰기"},
    # ---------- result window context menu, toasts ----------
    "复制图片": {"zh-tw": "複製圖片", "en": "Copy image", "ja": "画像をコピー", "ko": "이미지 복사"},
    "复制文字": {"zh-tw": "複製文字", "en": "Copy text", "ja": "テキストをコピー", "ko": "텍스트 복사"},
    "保存图片…": {"zh-tw": "儲存圖片…", "en": "Save image…", "ja": "画像を保存…", "ko": "이미지 저장…"},
    "重新翻译": {"zh-tw": "重新翻譯", "en": "Translate again", "ja": "再翻訳", "ko": "다시 번역"},
    "关闭": {"zh-tw": "關閉", "en": "Close", "ja": "閉じる", "ko": "닫기"},
    "Esc 关闭 · 空格看原文 · Ctrl+C 复制图片 · 右键更多": {
        "zh-tw": "Esc 關閉 · 空白鍵看原文 · Ctrl+C 複製圖片 · 右鍵更多",
        "en": "Esc close · Space shows the original · Ctrl+C copy image · right-click for more",
        "ja": "Esc 閉じる · Space 原文を表示 · Ctrl+C 画像をコピー · 右クリックでその他",
        "ko": "Esc 닫기 · Space 원문 보기 · Ctrl+C 이미지 복사 · 우클릭 더 보기"},
    "还在翻译，请稍等": {"zh-tw": "還在翻譯，請稍等", "en": "Still translating, one moment", "ja": "翻訳中です。少々お待ちください", "ko": "아직 번역 중입니다. 잠시만 기다려 주세요"},
    "这次还没翻译完，请稍等": {"zh-tw": "這次還沒翻譯完，請稍等", "en": "This one isn't finished yet, one moment", "ja": "まだ翻訳が終わっていません。少々お待ちください", "ko": "아직 번역이 끝나지 않았습니다. 잠시만 기다려 주세요"},
    "已复制译文图片，可以直接粘贴到微信、QQ、Word 等": {"zh-tw": "已複製譯文圖片，可以直接貼到 LINE、Word 等", "en": "Translated image copied. Paste it into chat apps, Word, etc.", "ja": "翻訳画像をコピーしました。チャットや Word などにそのまま貼り付けられます", "ko": "번역 이미지를 복사했습니다. 메신저나 Word 등에 바로 붙여넣을 수 있습니다"},
    "已复制译文文字": {"zh-tw": "已複製譯文文字", "en": "Translated text copied", "ja": "翻訳テキストをコピーしました", "ko": "번역 텍스트를 복사했습니다"},
    "已复制译文图片": {"zh-tw": "已複製譯文圖片", "en": "Translated image copied", "ja": "翻訳画像をコピーしました", "ko": "번역 이미지를 복사했습니다"},
    "保存翻译后的图片": {"zh-tw": "儲存翻譯後的圖片", "en": "Save translated image", "ja": "翻訳後の画像を保存", "ko": "번역된 이미지 저장"},
    "翻译": {"zh-tw": "翻譯", "en": "translation", "ja": "翻訳", "ko": "번역"},
    "PNG 图片": {"zh-tw": "PNG 圖片", "en": "PNG image", "ja": "PNG 画像", "ko": "PNG 이미지"},
    "JPG 图片": {"zh-tw": "JPG 圖片", "en": "JPG image", "ja": "JPG 画像", "ko": "JPG 이미지"},
    "图片已保存": {"zh-tw": "圖片已儲存", "en": "Image saved", "ja": "画像を保存しました", "ko": "이미지를 저장했습니다"},
    "保存失败：{err}": {"zh-tw": "儲存失敗：{err}", "en": "Save failed: {err}", "ja": "保存に失敗しました：{err}", "ko": "저장 실패: {err}"},
    # ---------- popup ----------
    "正在翻译…": {"zh-tw": "正在翻譯…", "en": "Translating…", "ja": "翻訳中…", "ko": "번역 중…"},
    "知道了": {"zh-tw": "知道了", "en": "OK", "ja": "OK", "ko": "확인"},
    "打开配置文件": {"zh-tw": "開啟設定檔", "en": "Open config file", "ja": "設定ファイルを開く", "ko": "설정 파일 열기"},
    "✓ 已复制到剪贴板": {"zh-tw": "✓ 已複製到剪貼簿", "en": "✓ Copied to clipboard", "ja": "✓ クリップボードにコピーしました", "ko": "✓ 클립보드에 복사했습니다"},
    "翻译结果": {"zh-tw": "翻譯結果", "en": "Translation", "ja": "翻訳結果", "ko": "번역 결과"},
    "没有识别到文字位置，改用弹窗显示": {"zh-tw": "沒有辨識到文字位置，改用彈窗顯示", "en": "No text positions detected, showing as popup", "ja": "文字の位置を検出できなかったため、ポップアップで表示します", "ko": "텍스트 위치를 인식하지 못해 팝업으로 표시합니다"},
    # ---------- errors, status ----------
    "Metaphrasis · 需要设置 API Key": {"zh-tw": "Metaphrasis · 需要設定 API Key", "en": "Metaphrasis · API key needed", "ja": "Metaphrasis · API キーの設定が必要です", "ko": "Metaphrasis · API 키 설정 필요"},
    "Metaphrasis · 出错了": {"zh-tw": "Metaphrasis · 出錯了", "en": "Metaphrasis · Error", "ja": "Metaphrasis · エラー", "ko": "Metaphrasis · 오류"},
    "config.ini 里的快捷键 “{t}” 无法识别：{err}\n已暂时改用默认的 {d}。": {
        "zh-tw": "config.ini 裡的快捷鍵 “{t}” 無法辨識：{err}\n已暫時改用預設的 {d}。",
        "en": "The hotkey “{t}” in config.ini could not be parsed: {err}\nUsing the default {d} for now.",
        "ja": "config.ini のショートカット “{t}” を認識できません：{err}\n一時的に既定の {d} を使います。",
        "ko": "config.ini의 단축키 “{t}”을(를) 인식할 수 없습니다: {err}\n임시로 기본값 {d}을(를) 사용합니다."},
    "快捷键 {key} 注册失败，可能已经被其他程序占用。\n\n请在 config.ini 的 [hotkey] 里换一个组合，然后重启本工具（托盘图标右键 → 退出，再双击启动）。": {
        "zh-tw": "快捷鍵 {key} 註冊失敗，可能已經被其他程式佔用。\n\n請在 config.ini 的 [hotkey] 裡換一個組合，然後重新啟動本工具（系統匣圖示右鍵 → 結束，再按兩下啟動）。",
        "en": "Could not register the hotkey {key}; another program probably uses it.\n\nChange it under [hotkey] in config.ini, then restart the tool (right-click the tray icon → Quit, then start it again).",
        "ja": "ショートカット {key} を登録できませんでした。他のプログラムが使用している可能性があります。\n\nconfig.ini の [hotkey] で別の組み合わせに変更し、ツールを再起動してください（トレイアイコンを右クリック → 終了、その後もう一度起動）。",
        "ko": "단축키 {key}을(를) 등록하지 못했습니다. 다른 프로그램이 사용 중일 수 있습니다.\n\nconfig.ini의 [hotkey]에서 다른 조합으로 바꾼 뒤 도구를 다시 시작하세요(트레이 아이콘 우클릭 → 종료 후 다시 실행)."},
    "输入框转换的快捷键 {key} 注册失败，可能已经被其他程序占用。\n\n请在 config.ini 的 [hotkey] 里加一行 convert = 别的组合键（已经有这一行就直接改），不想用这个功能就写 convert = off，然后重启本工具（托盘图标右键 → 退出，再双击启动）。": {
        "zh-tw": "輸入框轉換的快捷鍵 {key} 註冊失敗，可能已經被其他程式佔用。\n\n請在 config.ini 的 [hotkey] 裡加一行 convert = 別的組合鍵（已經有這一行就直接改），不想用這個功能就寫 convert = off，然後重新啟動本工具（系統匣圖示右鍵 → 結束，再按兩下啟動）。",
        "en": "Could not register {key}, the hotkey for converting what you typed; another program probably uses it.\n\nUnder [hotkey] in config.ini, add a line convert = <other keys> (or change the line if it is there); to do without this feature, write convert = off. Then restart the tool (right-click the tray icon → Quit, then start it again).",
        "ja": "入力欄変換のショートカット {key} を登録できませんでした。他のプログラムが使用している可能性があります。\n\nconfig.ini の [hotkey] に convert = 別の組み合わせ の行を追加してください（すでにある場合はその行を変更）。この機能を使わない場合は convert = off と書きます。その後ツールを再起動してください（トレイアイコンを右クリック → 終了、その後もう一度起動）。",
        "ko": "입력창 변환 단축키 {key}을(를) 등록하지 못했습니다. 다른 프로그램이 사용 중일 수 있습니다.\n\nconfig.ini의 [hotkey]에 convert = 다른 조합 줄을 추가하세요(이미 있으면 그 줄을 고치세요). 이 기능을 쓰지 않으려면 convert = off 라고 쓰세요. 그런 다음 도구를 다시 시작하세요(트레이 아이콘 우클릭 → 종료 후 다시 실행)."},
    "已关闭": {"zh-tw": "已關閉", "en": "off", "ja": "オフ", "ko": "꺼짐"},
    "截屏失败：{e}": {"zh-tw": "截圖失敗：{e}", "en": "Screen capture failed: {e}", "ja": "画面のキャプチャに失敗しました：{e}", "ko": "화면 캡처에 실패했습니다: {e}"},
    "缺少运行组件，请双击“{bat}”。\n{e}": {"zh-tw": "缺少執行元件，請按兩下“{bat}”。\n{e}", "en": "A required component is missing. Double-click “{bat}”.\n{e}", "ja": "必要なコンポーネントがありません。“{bat}” をダブルクリックしてください。\n{e}", "ko": "필요한 구성 요소가 없습니다. “{bat}”을(를) 더블클릭하세요.\n{e}"},
    "拖动鼠标框选要翻译的区域　　Esc / 右键 取消": {"zh-tw": "拖曳滑鼠框選要翻譯的區域　　Esc / 右鍵 取消", "en": "Drag to select the area to translate　　Esc / right-click to cancel", "ja": "ドラッグして翻訳する範囲を選択　　Esc / 右クリックでキャンセル", "ko": "번역할 영역을 드래그해서 선택하세요　　Esc / 오른쪽 클릭으로 취소"},
    "框选的内容本来就是{lang}，不用翻译": {"zh-tw": "框選的內容本來就是{lang}，不用翻譯", "en": "The selection is already in {lang}; there is nothing to translate", "ja": "選択した内容はすでに{lang}なので、翻訳は不要です", "ko": "선택한 내용이 이미 {lang}이므로 번역할 필요가 없습니다"},
    "仍然翻译 (Enter)": {"zh-tw": "仍然翻譯 (Enter)", "en": "Translate anyway (Enter)", "ja": "それでも翻訳 (Enter)", "ko": "그래도 번역 (Enter)"},
    "翻译时出错：{e}\n（详细信息见 运行日志.txt）": {"zh-tw": "翻譯時出錯：{e}\n（詳細資訊見 运行日志.txt）", "en": "Translation failed: {e}\n(details in 运行日志.txt)", "ja": "翻訳中にエラーが発生しました：{e}\n（詳細は 运行日志.txt を参照）", "ko": "번역 중 오류가 발생했습니다: {e}\n(자세한 내용은 运行日志.txt 참조)"},
    "复制图片失败：{e}": {"zh-tw": "複製圖片失敗：{e}", "en": "Could not copy the image: {e}", "ja": "画像をコピーできませんでした：{e}", "ko": "이미지를 복사하지 못했습니다: {e}"},
    "打不开 {path}：{e}": {"zh-tw": "打不開 {path}：{e}", "en": "Could not open {path}: {e}", "ja": "{path} を開けません：{e}", "ko": "{path}을(를) 열 수 없습니다: {e}"},
    "Metaphrasis 已经在运行了。\n\n托盘图标在任务栏右下角（可能收在 ^ 里面）。": {
        "zh-tw": "Metaphrasis 已經在執行了。\n\n系統匣圖示在工作列右下角（可能收在 ^ 裡面）。",
        "en": "Metaphrasis is already running.\n\nThe tray icon is at the bottom right of the taskbar (it may be hidden under ^).",
        "ja": "Metaphrasis はすでに実行中です。\n\nトレイアイコンはタスクバーの右下にあります（^ の中に隠れていることがあります）。",
        "ko": "Metaphrasis가 이미 실행 중입니다.\n\n트레이 아이콘은 작업 표시줄 오른쪽 아래에 있습니다(^ 안에 숨어 있을 수 있습니다)."},
    "启动失败：{e}\n\n详细信息见 运行日志.txt": {"zh-tw": "啟動失敗：{e}\n\n詳細資訊見 运行日志.txt", "en": "Failed to start: {e}\n\nDetails in 运行日志.txt", "ja": "起動に失敗しました：{e}\n\n詳細は 运行日志.txt を参照", "ko": "시작하지 못했습니다: {e}\n\n자세한 내용은 运行日志.txt 참조"},
    # ---------- API errors (translator.py) ----------
    "API Key 无效或没有权限（{status}），请检查 config.ini 里的 api_key。\n{short}": {
        "zh-tw": "API Key 無效或沒有權限（{status}），請檢查 config.ini 裡的 api_key。\n{short}",
        "en": "API key invalid or lacks permission ({status}). Check api_key in config.ini.\n{short}",
        "ja": "API キーが無効か権限がありません（{status}）。config.ini の api_key を確認してください。\n{short}",
        "ko": "API 키가 잘못되었거나 권한이 없습니다({status}). config.ini의 api_key를 확인하세요.\n{short}"},
    "接口不接受模型 {model}（{status}）：名字可能写错了，或这家接口没有这个模型。请检查 config.ini 里的 model，或右键托盘图标在“模型”里重新选一个。\n{short}": {
        "zh-tw": "介面不接受模型 {model}（{status}）：名稱可能寫錯了，或這家介面沒有這個模型。請檢查 config.ini 裡的 model，或在系統匣圖示上按右鍵，在「模型」裡重新選一個。\n{short}",
        "en": "The service does not accept the model {model} ({status}): the name may be mistyped, or this service does not have it. Check model in config.ini, or right-click the tray icon and pick one under “Model”.\n{short}",
        "ja": "このサービスはモデル {model} を受け付けません（{status}）。名前の入力ミスか、このサービスにないモデルです。config.ini の model を確認するか、トレイアイコンを右クリックして「モデル」から選び直してください。\n{short}",
        "ko": "이 서비스는 모델 {model}을(를) 받지 않습니다({status}). 이름을 잘못 입력했거나 이 서비스에 없는 모델입니다. config.ini의 model을 확인하거나, 트레이 아이콘을 오른쪽 클릭해 “모델”에서 다시 선택하세요.\n{short}"},
    "找不到模型或接口地址不对（404）：请检查 config.ini 里的 base_url 和 model。\n{short}": {
        "zh-tw": "找不到模型或介面位址不對（404）：請檢查 config.ini 裡的 base_url 和 model。\n{short}",
        "en": "Model not found or wrong endpoint (404): check base_url and model in config.ini.\n{short}",
        "ja": "モデルが見つからないか、エンドポイントが間違っています（404）。config.ini の base_url と model を確認してください。\n{short}",
        "ko": "모델을 찾을 수 없거나 주소가 잘못되었습니다(404). config.ini의 base_url과 model을 확인하세요.\n{short}"},
    "额度不足或请求太频繁（{status}），请到该平台查看用量。\n{short}": {
        "zh-tw": "額度不足或請求太頻繁（{status}），請到該平台查看用量。\n{short}",
        "en": "Out of quota or too many requests ({status}). Check your usage on that platform.\n{short}",
        "ja": "残高不足またはリクエストが多すぎます（{status}）。プラットフォームで使用量を確認してください。\n{short}",
        "ko": "한도가 부족하거나 요청이 너무 많습니다({status}). 해당 플랫폼에서 사용량을 확인하세요.\n{short}"},
    "接口暂时出错（{status}），请稍后再试。": {"zh-tw": "介面暫時出錯（{status}），請稍後再試。", "en": "The service returned an error ({status}). Try again later.", "ja": "サービス側で一時的なエラーです（{status}）。しばらくしてからもう一度お試しください。", "ko": "서비스에 일시적인 오류가 있습니다({status}). 잠시 후 다시 시도하세요."},
    "请求被拒绝（{status}）：{short}": {"zh-tw": "請求被拒絕（{status}）：{short}", "en": "Request rejected ({status}): {short}", "ja": "リクエストが拒否されました（{status}）：{short}", "ko": "요청이 거부되었습니다({status}): {short}"},
    "连接接口超时，请检查网络（必要时在 config.ini 里设置 proxy）。": {"zh-tw": "連線介面逾時，請檢查網路（必要時在 config.ini 裡設定 proxy）。", "en": "The connection timed out. Check your network (set proxy in config.ini if needed).", "ja": "接続がタイムアウトしました。ネットワークを確認してください（必要なら config.ini で proxy を設定）。", "ko": "연결 시간이 초과되었습니다. 네트워크를 확인하세요(필요하면 config.ini에서 proxy 설정)."},
    "连不上接口 {url}：{e}": {"zh-tw": "連不上介面 {url}：{e}", "en": "Cannot reach {url}: {e}", "ja": "{url} に接続できません：{e}", "ko": "{url}에 연결할 수 없습니다: {e}"},
    "接口反复拒绝请求，请检查 config.ini 里的 base_url 和 model。": {"zh-tw": "介面反覆拒絕請求，請檢查 config.ini 裡的 base_url 和 model。", "en": "The endpoint keeps rejecting requests. Check base_url and model in config.ini.", "ja": "エンドポイントがリクエストを拒否し続けています。config.ini の base_url と model を確認してください。", "ko": "엔드포인트가 요청을 계속 거부합니다. config.ini의 base_url과 model을 확인하세요."},
    "API Key 无效或已被停用，请检查 config.ini 里的 api_key。": {"zh-tw": "API Key 無效或已被停用，請檢查 config.ini 裡的 api_key。", "en": "API key invalid or disabled. Check api_key in config.ini.", "ja": "API キーが無効か停止されています。config.ini の api_key を確認してください。", "ko": "API 키가 잘못되었거나 비활성화되었습니다. config.ini의 api_key를 확인하세요."},
    "这个 API Key 没有权限使用模型 {model}：{msg}": {"zh-tw": "這個 API Key 沒有權限使用模型 {model}：{msg}", "en": "This API key has no access to the model {model}: {msg}", "ja": "この API キーにはモデル {model} を使う権限がありません：{msg}", "ko": "이 API 키는 모델 {model}을(를) 사용할 권한이 없습니다: {msg}"},
    "找不到模型 {model}，请检查 config.ini 里的 model。": {"zh-tw": "找不到模型 {model}，請檢查 config.ini 裡的 model。", "en": "Model {model} not found. Check model in config.ini.", "ja": "モデル {model} が見つかりません。config.ini の model を確認してください。", "ko": "모델 {model}을(를) 찾을 수 없습니다. config.ini의 model을 확인하세요."},
    "请求太频繁或账户额度不足，请稍后再试，或到 Claude 控制台查看用量。": {"zh-tw": "請求太頻繁或帳戶額度不足，請稍後再試，或到 Claude 控制台查看用量。", "en": "Too many requests or out of credit. Try again later, or check your usage in the Claude Console.", "ja": "リクエストが多すぎるか残高が不足しています。しばらくしてから再試行するか、Claude Console で使用量を確認してください。", "ko": "요청이 너무 많거나 잔액이 부족합니다. 잠시 후 다시 시도하거나 Claude Console에서 사용량을 확인하세요."},
    "API 账户余额不足，请到 Claude 控制台充值。": {"zh-tw": "API 帳戶餘額不足，請到 Claude 控制台儲值。", "en": "Your API balance is empty. Add credit in the Claude Console.", "ja": "API の残高がありません。Claude Console でチャージしてください。", "ko": "API 잔액이 부족합니다. Claude Console에서 충전하세요."},
    "请求被拒绝：{msg}": {"zh-tw": "請求被拒絕：{msg}", "en": "Request rejected: {msg}", "ja": "リクエストが拒否されました：{msg}", "ko": "요청이 거부되었습니다: {msg}"},
    "连接 Claude 超时，请检查网络（必要时在 config.ini 里设置 proxy）。": {"zh-tw": "連線 Claude 逾時，請檢查網路（必要時在 config.ini 裡設定 proxy）。", "en": "The connection to Claude timed out. Check your network (set proxy in config.ini if needed).", "ja": "Claude への接続がタイムアウトしました。ネットワークを確認してください（必要なら config.ini で proxy を設定）。", "ko": "Claude 연결 시간이 초과되었습니다. 네트워크를 확인하세요(필요하면 config.ini에서 proxy 설정)."},
    "连不上 Claude 服务器，请检查网络；如果需要代理，请在 config.ini 里填写 proxy。": {"zh-tw": "連不上 Claude 伺服器，請檢查網路；如果需要代理，請在 config.ini 裡填寫 proxy。", "en": "Cannot reach the Claude servers. Check your network; if you need a proxy, set proxy in config.ini.", "ja": "Claude のサーバーに接続できません。ネットワークを確認し、プロキシが必要なら config.ini の proxy に設定してください。", "ko": "Claude 서버에 연결할 수 없습니다. 네트워크를 확인하고, 프록시가 필요하면 config.ini의 proxy를 설정하세요."},
    "Claude 服务器暂时出错（{status}），请稍后再试。": {"zh-tw": "Claude 伺服器暫時出錯（{status}），請稍後再試。", "en": "Claude's servers returned an error ({status}). Try again later.", "ja": "Claude のサーバーで一時的なエラーです（{status}）。しばらくしてからもう一度お試しください。", "ko": "Claude 서버에 일시적인 오류가 있습니다({status}). 잠시 후 다시 시도하세요."},
    "API 返回错误（{status}）：{msg}": {"zh-tw": "API 回傳錯誤（{status}）：{msg}", "en": "API error ({status}): {msg}", "ja": "API エラー（{status}）：{msg}", "ko": "API 오류({status}): {msg}"},
    "安全过滤拒绝了这段内容（多半是误判，常见于提到密钥、密码、账号的文字）。\n换个范围框选，避开那几行再试。": {
        "zh-tw": "安全過濾拒絕了這段內容（多半是誤判，常見於提到金鑰、密碼、帳號的文字）。\n換個範圍框選，避開那幾行再試。",
        "en": "The safety filter refused this content (usually a false positive; common with text about keys, passwords or accounts).\nSelect a different area that avoids those lines and try again.",
        "ja": "安全フィルターがこの内容を拒否しました（多くは誤判定で、キーやパスワード、アカウントに関する文字でよく起きます）。\nその行を避けて別の範囲を選び直してください。",
        "ko": "안전 필터가 이 내용을 거부했습니다(대부분 오판이며 키, 비밀번호, 계정 관련 텍스트에서 흔합니다).\n해당 줄을 피해 다른 영역을 선택해 다시 시도하세요."},
    "截图里的文字太多，译文被截断了，请分成几次框选。": {"zh-tw": "截圖裡的文字太多，譯文被截斷了，請分成幾次框選。", "en": "Too much text in the screenshot; the translation was cut off. Select it in smaller parts.", "ja": "文字が多すぎて翻訳が途中で切れました。何回かに分けて選択してください。", "ko": "텍스트가 너무 많아 번역이 잘렸습니다. 여러 번에 나누어 선택하세요."},
    "模型返回的格式不正确，请重试。": {"zh-tw": "模型回傳的格式不正確，請重試。", "en": "The model returned malformed output. Try again.", "ja": "モデルの応答形式が正しくありません。もう一度お試しください。", "ko": "모델의 응답 형식이 올바르지 않습니다. 다시 시도하세요."},
    "⚠ 这几行被安全过滤拦下了（误判），没有译文": {"zh-tw": "⚠ 這幾行被安全過濾攔下了（誤判），沒有譯文", "en": "⚠ These lines were blocked by the safety filter (false positive); no translation", "ja": "⚠ この数行は安全フィルターに止められました（誤判定）。訳文なし", "ko": "⚠ 이 줄들은 안전 필터에 걸렸습니다(오판). 번역 없음"},
    "截图里没有找到需要翻译的文字。": {"zh-tw": "截圖裡沒有找到需要翻譯的文字。", "en": "No text to translate was found in the screenshot.", "ja": "翻訳する文字が見つかりませんでした。", "ko": "번역할 텍스트를 찾지 못했습니다."},
    # ---------- config errors (settings.py) ----------
    "config.ini 格式有误，请检查：\n{e}": {"zh-tw": "config.ini 格式有誤，請檢查：\n{e}", "en": "config.ini is malformed:\n{e}", "ja": "config.ini の書式に誤りがあります：\n{e}", "ko": "config.ini 형식에 오류가 있습니다:\n{e}"},
    "第 {n} 行": {"zh-tw": "第 {n} 行", "en": "line {n}", "ja": "{n} 行目", "ko": "{n}번째 줄"},
    "系统的代理设置（环境变量或 Windows 的代理设置）是 socks 代理：{proxy}，本工具用不了。\n请在 config.ini 的 proxy 里填 http:// 开头的代理地址（填了就不再跟随系统的设置），例如 http://127.0.0.1:7890": {
        "zh-tw": "系統的代理設定（環境變數或 Windows 的代理設定）是 socks 代理：{proxy}，本工具用不了。\n請在 config.ini 的 proxy 裡填 http:// 開頭的代理位址（填了就不再跟隨系統的設定），例如 http://127.0.0.1:7890",
        "en": "The system's proxy setting (an environment variable or Windows' proxy setting) is a SOCKS proxy: {proxy}, which this tool cannot use.\nPut a proxy address that starts with http:// into proxy in config.ini (the system's setting is then no longer followed), for example http://127.0.0.1:7890",
        "ja": "システムのプロキシ設定（環境変数または Windows のプロキシ設定）が SOCKS プロキシです：{proxy}。このツールでは使えません。\nconfig.ini の proxy に http:// で始まるプロキシのアドレスを書いてください（書くとシステムの設定には従わなくなります）。例：http://127.0.0.1:7890",
        "ko": "시스템의 프록시 설정(환경 변수 또는 Windows 프록시 설정)이 SOCKS 프록시입니다: {proxy}. 이 도구에서는 사용할 수 없습니다.\nconfig.ini의 proxy에 http://로 시작하는 프록시 주소를 입력해 주세요(입력하면 시스템 설정을 더 이상 따르지 않습니다). 예: http://127.0.0.1:7890"},
    "config.ini 里的 proxy 是 socks 代理，本工具用不了。\n请改填 http:// 开头的代理地址（代理软件一般也提供），例如 http://127.0.0.1:7890": {
        "zh-tw": "config.ini 裡的 proxy 是 socks 代理，本工具用不了。\n請改填 http:// 開頭的代理位址（代理軟體一般也提供），例如 http://127.0.0.1:7890",
        "en": "The proxy in config.ini is a SOCKS proxy, which this tool cannot use.\nPut an address that starts with http:// there instead (proxy software usually offers one too), for example http://127.0.0.1:7890",
        "ja": "config.ini の proxy は SOCKS プロキシで、このツールでは使えません。\nhttp:// で始まるプロキシのアドレスに書き換えてください（プロキシソフトはたいていこちらも用意しています）。例：http://127.0.0.1:7890",
        "ko": "config.ini의 proxy가 SOCKS 프록시인데, 이 도구에서는 쓸 수 없습니다.\nhttp://로 시작하는 프록시 주소로 바꿔 주세요(프록시 프로그램은 대개 이것도 제공합니다). 예: http://127.0.0.1:7890"},
    "不用代理的话，让 proxy 空着就行。": {"zh-tw": "不用代理的話，讓 proxy 空著就行。", "en": "For no proxy, leave proxy empty.",
                                     "ja": "プロキシを使わない場合は、proxy を空のままにしてください。", "ko": "프록시를 쓰지 않으려면 proxy를 비워 두세요."},
    "config.ini 里的 proxy 填写有误：{proxy}\n写法：http://地址:端口，例如 http://127.0.0.1:7890": {
        "zh-tw": "config.ini 裡的 proxy 填寫有誤：{proxy}\n寫法：http://位址:連接埠，例如 http://127.0.0.1:7890",
        "en": "Invalid proxy in config.ini: {proxy}\nWrite it as http://address:port, for example http://127.0.0.1:7890",
        "ja": "config.ini の proxy の書き方に誤りがあります：{proxy}\n書き方：http://アドレス:ポート（例：http://127.0.0.1:7890）",
        "ko": "config.ini의 proxy가 잘못 적혀 있습니다: {proxy}\n쓰는 법: http://주소:포트, 예: http://127.0.0.1:7890"},
    "接口没有收下这张截图：{said}\n这段文字本机又没能认出来，所以这次没有可翻译的内容。": {
        "zh-tw": "介面沒有收下這張截圖：{said}\n這段文字本機又沒能認出來，所以這次沒有可翻譯的內容。",
        "en": "The service did not take this screenshot: {said}\nThe text in it could not be read on this computer either, so there is nothing to translate this time.",
        "ja": "サービスがこのスクリーンショットを受け付けませんでした：{said}\nこの範囲の文字はこのパソコンでも読み取れなかったため、今回は翻訳するものがありません。",
        "ko": "서비스가 이 스크린샷을 받지 않았습니다: {said}\n이 영역의 글자는 이 컴퓨터에서도 읽지 못해 이번에는 번역할 내용이 없습니다."},
    "这个模型看不了图，这段文字本机又没能认出来，所以没有可翻译的内容。\n请换一个能看图的模型（右键托盘图标，在“模型”里选）。": {
        "zh-tw": "這個模型看不了圖，這段文字本機又沒能認出來，所以沒有可翻譯的內容。\n請換一個能看圖的模型（右鍵系統匣圖示，在「模型」裡選）。",
        "en": "This model cannot see images, and the text in this selection could not be read on this computer, so there is nothing to translate.\nChoose a model that can see images (right-click the tray icon, under \"Model\").",
        "ja": "このモデルは画像を見られず、この範囲の文字はこのパソコンでも読み取れなかったため、翻訳するものがありません。\n画像を見られるモデルに切り替えてください（トレイアイコンを右クリックし、「モデル」から選択）。",
        "ko": "이 모델은 이미지를 볼 수 없고, 이 영역의 글자는 이 컴퓨터에서도 읽지 못해 번역할 내용이 없습니다.\n이미지를 볼 수 있는 모델로 바꿔 주세요(트레이 아이콘을 우클릭한 뒤 \"모델\"에서 선택)."},
    "config.ini 里写的是 vision = false：这个模型要是其实能看图，请改回 auto。": {
        "zh-tw": "config.ini 裡寫的是 vision = false：這個模型要是其實能看圖，請改回 auto。",
        "en": "config.ini says vision = false: if this model can in fact see images, set it back to auto.",
        "ja": "config.ini に vision = false と書かれています。このモデルが実際には画像を見られる場合は、auto に戻してください。",
        "ko": "config.ini에 vision = false라고 적혀 있습니다. 이 모델이 실제로 이미지를 볼 수 있다면 auto로 되돌려 주세요."},
    "config.ini 里的 provider 填写有误：{provider}\n可选：claude、openai": {"zh-tw": "config.ini 裡的 provider 填寫有誤：{provider}\n可選：claude、openai", "en": "Invalid provider in config.ini: {provider}\nOptions: claude, openai", "ja": "config.ini の provider が正しくありません：{provider}\n選択肢：claude、openai", "ko": "config.ini의 provider가 잘못되었습니다: {provider}\n선택 가능: claude, openai"},
    "config.ini 里的 model 填写有误：{model}\n可选：{models}": {"zh-tw": "config.ini 裡的 model 填寫有誤：{model}\n可選：{models}", "en": "Invalid model in config.ini: {model}\nOptions: {models}", "ja": "config.ini の model が正しくありません：{model}\n選択肢：{models}", "ko": "config.ini의 model이 잘못되었습니다: {model}\n선택 가능: {models}"},
    "config.ini 里的 base_url 要以 http:// 或 https:// 开头：{url}": {"zh-tw": "config.ini 裡的 base_url 要以 http:// 或 https:// 開頭：{url}", "en": "base_url in config.ini must start with http:// or https://: {url}", "ja": "config.ini の base_url は http:// か https:// で始めてください：{url}", "ko": "config.ini의 base_url은 http:// 또는 https://로 시작해야 합니다: {url}"},
    "config.ini 里的 base_url 写得不对，读不出是哪个地址：{url}": {"zh-tw": "config.ini 裡的 base_url 寫得不對，讀不出是哪個位址：{url}", "en": "base_url in config.ini is not written right: no address can be read out of it: {url}", "ja": "config.ini の base_url の書き方が正しくなく、どのアドレスか読み取れません：{url}", "ko": "config.ini의 base_url이 잘못 적혀 있어 어느 주소인지 알 수 없습니다: {url}"},
    "config.ini 里的 base_url 用的是不加密的 http://，API Key 和截图会明文传出去。请改成 https://（只有本机和局域网地址才允许 http）：{url}": {
        "zh-tw": "config.ini 裡的 base_url 用的是未加密的 http://，API Key 和截圖會以明文傳出去。請改成 https://（只有本機和區域網路位址才允許 http）：{url}",
        "en": "base_url in config.ini uses unencrypted http://, so the API key and screenshots would travel in clear text. Use https:// (http is only accepted for this machine or the local network): {url}",
        "ja": "config.ini の base_url が暗号化されていない http:// です。API キーとスクリーンショットが平文で送信されます。https:// にしてください（http はこの PC とローカルネットワークのみ可）：{url}",
        "ko": "config.ini의 base_url이 암호화되지 않은 http://입니다. API 키와 스크린샷이 평문으로 전송됩니다. https://로 바꾸세요(http는 이 PC와 로컬 네트워크에서만 허용): {url}"},
    "还没有填写 API Key。\n\n请打开本工具文件夹里的 config.ini，把 API Key 粘贴到 “api_key =” 后面，保存即可，不需要重启。": {
        "zh-tw": "還沒有填寫 API Key。\n\n請開啟本工具資料夾裡的 config.ini，把 API Key 貼到 “api_key =” 後面，儲存即可，不需要重新啟動。",
        "en": "No API key yet.\n\nOpen config.ini in the program folder, paste your API key after “api_key =” and save. No restart needed.",
        "ja": "API キーがまだ設定されていません。\n\nプログラムのフォルダーにある config.ini を開き、“api_key =” の後に API キーを貼り付けて保存してください。再起動は不要です。",
        "ko": "아직 API 키가 없습니다.\n\n프로그램 폴더의 config.ini를 열어 “api_key =” 뒤에 API 키를 붙여넣고 저장하세요. 다시 시작할 필요는 없습니다."},
    "config.ini 里的 api_key 含有空格或中文字符，请检查是否粘贴完整、正确。": {"zh-tw": "config.ini 裡的 api_key 含有空格或中文字元，請檢查是否貼上完整、正確。", "en": "api_key in config.ini contains spaces or non-ASCII characters. Check that it was pasted completely and correctly.", "ja": "config.ini の api_key に空白や全角文字が含まれています。正しく貼り付けられているか確認してください。", "ko": "config.ini의 api_key에 공백이나 비ASCII 문자가 있습니다. 올바르게 붙여넣었는지 확인하세요."},
    # ---------- history file ----------
    "【原文】": {"zh-tw": "【原文】", "en": "[Source]", "ja": "【原文】", "ko": "[원문]"},
    "【译文】": {"zh-tw": "【譯文】", "en": "[Translation]", "ja": "【訳文】", "ko": "[번역]"},
    "（日文等本机 OCR 不支持的文字：原文由模型直接从截图读取）": {
        "zh-tw": "（日文等本機 OCR 不支援的文字：原文由模型直接從截圖讀取）",
        "en": "(text the local OCR does not support, e.g. Japanese: the source was read from the screenshot by the model)",
        "ja": "（日本語などローカル OCR が対応していない文字：原文はモデルがスクリーンショットから直接読み取り）",
        "ko": "(일본어 등 로컬 OCR이 지원하지 않는 텍스트: 원문은 모델이 스크린샷에서 직접 읽음)"},
    "（OCR 没有识别出原文，译文由模型直接从截图读取）": {
        "zh-tw": "（OCR 沒有辨識出原文，譯文由模型直接從截圖讀取）",
        "en": "(the OCR found no text: the translation was read from the screenshot by the model)",
        "ja": "（OCR で原文を認識できませんでした：訳文はモデルがスクリーンショットから直接読み取り）",
        "ko": "(OCR이 원문을 인식하지 못함: 번역문은 모델이 스크린샷에서 직접 읽음)"},
    # ---------- the first-run guide (guide.py) ----------
    "跳过": {
        "zh-tw": "跳過",
        "en": "Skip",
        "ja": "スキップ",
        "ko": "건너뛰기"},
    "开始": {
        "zh-tw": "開始",
        "en": "Start",
        "ja": "はじめる",
        "ko": "시작"},
    "下一步": {
        "zh-tw": "下一步",
        "en": "Next",
        "ja": "次へ",
        "ko": "다음"},
    "完成": {
        "zh-tw": "完成",
        "en": "Done",
        "ja": "完了",
        "ko": "완료"},
    "框一块屏幕，原地翻译。\n在输入框里打完字，按一下换成另一种语言。": {
        "zh-tw": "框一塊螢幕，原地翻譯。\n在輸入框裡打完字，按一下換成另一種語言。",
        "en": "Select part of the screen, and it is translated in place.\nType in any input box, press a key, and it turns into another language.",
        "ja": "画面の一部を選ぶと、その場で翻訳されます。\n入力欄に打った文字を、キーひとつで別の言語に変えられます。",
        "ko": "화면의 한 부분을 선택하면 그 자리에서 번역됩니다.\n입력창에 쓴 글을 키 하나로 다른 언어로 바꿉니다."},
    "花一分钟带你走一遍。": {
        "zh-tw": "花一分鐘帶你走一遍。",
        "en": "A one-minute walk through it.",
        "ja": "1分ほどでひととおりご案内します。",
        "ko": "1분이면 한 번 둘러볼 수 있습니다."},
    "先填一个 Key": {
        "zh-tw": "先填一個 Key",
        "en": "First, a key",
        "ja": "まず Key を入力",
        "ko": "먼저 Key 입력"},
    "Key 是 AI 公司给你的一串密码，程序用它替你请 AI 翻译。要到那家公司的网站上自己开一个，费用付给那家公司，不经过本程序。": {
        "zh-tw": "Key 是 AI 公司給你的一串密碼，程式用它替你請 AI 翻譯。要到那家公司的網站上自己開一個，費用付給那家公司，不經過本程式。",
        "en": "A key is a password an AI company gives you; the program uses it to have the AI translate for you. You get one yourself on that company's website. What it costs is paid to that company, not through this program.",
        "ja": "Key は AI 企業が発行する合言葉のような文字列で、このプログラムはそれを使って AI に翻訳を頼みます。その企業のサイトで自分で発行します。料金はその企業に支払い、このプログラムは経由しません。",
        "ko": "Key는 AI 회사가 발급하는 암호 같은 문자열로, 프로그램은 이것으로 AI에게 번역을 맡깁니다. 해당 회사 웹사이트에서 직접 발급받습니다. 요금은 그 회사에 내며, 이 프로그램을 거치지 않습니다."},
    "用哪一家的": {
        "zh-tw": "用哪一家的",
        "en": "Whose key",
        "ja": "どの会社の Key ですか",
        "ko": "어느 회사의 Key인가요"},
    "请选择": {
        "zh-tw": "請選擇",
        "en": "Choose",
        "ja": "選択してください",
        "ko": "선택하세요"},
    "打开这家公司开 Key 的网页": {
        "zh-tw": "打開這家公司開 Key 的網頁",
        "en": "Open this company's page for keys",
        "ja": "この会社の Key 発行ページを開く",
        "ko": "이 회사의 Key 발급 페이지 열기"},
    "把 Key 粘贴到这里": {
        "zh-tw": "把 Key 貼到這裡",
        "en": "Paste the key here",
        "ja": "Key をここに貼り付け",
        "ko": "Key를 여기에 붙여넣기"},
    "这一项是装在你自己电脑上的模型，不用 Key。": {
        "zh-tw": "這一項是裝在你自己電腦上的模型，不用 Key。",
        "en": "This one is a model running on your own computer: it needs no key.",
        "ja": "これは自分のパソコンで動かすモデルです。Key は要りません。",
        "ko": "이것은 내 컴퓨터에서 실행하는 모델입니다. Key가 필요 없습니다."},
    "只保存在这台电脑上。": {
        "zh-tw": "只保存在這台電腦上。",
        "en": "It is kept on this computer only.",
        "ja": "このパソコンにだけ保存されます。",
        "ko": "이 컴퓨터에만 저장됩니다."},
    "用哪个模型": {
        "zh-tw": "用哪個模型",
        "en": "Which model",
        "ja": "どのモデルを使いますか",
        "ko": "어떤 모델을 쓸까요"},
    "正在向这家公司确认这个 Key…": {
        "zh-tw": "正在向這家公司確認這個 Key…",
        "en": "Asking the company about this key…",
        "ja": "この Key を会社に確認しています…",
        "ko": "이 Key를 회사에 확인하는 중…"},
    "这家公司不认这个 Key。看看是不是复制全了，公司有没有选对。": {
        "zh-tw": "這家公司不認這個 Key。看看是不是複製全了，公司有沒有選對。",
        "en": "The company does not accept this key. Check that all of it was copied and that the right company is chosen.",
        "ja": "この会社はこの Key を受け付けません。全部コピーできているか、会社の選択が合っているか確認してください。",
        "ko": "이 회사가 이 Key를 받아들이지 않습니다. 전부 복사했는지, 회사를 맞게 골랐는지 확인하세요."},
    "连不上这家公司的服务器。看看网络通不通，然后再试一次。": {
        "zh-tw": "連不上這家公司的伺服器。看看網路通不通，然後再試一次。",
        "en": "The company's server cannot be reached. Check the network, then try once more.",
        "ja": "この会社のサーバーに接続できません。ネットワークを確認して、もう一度お試しください。",
        "ko": "이 회사의 서버에 연결할 수 없습니다. 네트워크를 확인한 뒤 다시 시도하세요."},
    "没连上你电脑上的那个模型程序。看看它是不是开着，然后再试一次。": {
        "zh-tw": "沒連上你電腦上的那個模型程式。看看它是不是開著，然後再試一次。",
        "en": "The model program on your computer did not answer. See that it is running, then try once more.",
        "ja": "このパソコンのモデル用プログラムに接続できません。起動しているか確認して、もう一度お試しください。",
        "ko": "이 컴퓨터의 모델 프로그램에 연결할 수 없습니다. 실행 중인지 확인한 뒤 다시 시도하세요."},
    "正在看你电脑上装了哪些模型…": {
        "zh-tw": "正在看你電腦上裝了哪些模型…",
        "en": "Looking at which models are on your computer…",
        "ja": "このパソコンにあるモデルを確認しています…",
        "ko": "이 컴퓨터에 있는 모델을 확인하는 중…"},
    "你电脑上的那个模型程序里还没有模型。先在它里面装一个，然后再试一次。": {
        "zh-tw": "你電腦上的那個模型程式裡還沒有模型。先在它裡面裝一個，然後再試一次。",
        "en": "The model program on your computer has no model in it yet. Get one into it first, then try once more.",
        "ja": "このパソコンのモデル用プログラムには、まだモデルが入っていません。先にモデルを入れてから、もう一度お試しください。",
        "ko": "이 컴퓨터의 모델 프로그램에 아직 모델이 없습니다. 먼저 모델을 하나 받은 뒤 다시 시도하세요."},
    "这家公司没有列出能用的模型。看看这个 Key 的账户是不是已经开通了服务。": {
        "zh-tw": "這家公司沒有列出能用的模型。看看這個 Key 的帳戶是不是已經開通了服務。",
        "en": "The company listed no model that can be used. Check that the account this key belongs to has the service switched on.",
        "ja": "この会社から使えるモデルの一覧が返ってきませんでした。この Key のアカウントでサービスが有効になっているか確認してください。",
        "ko": "이 회사가 사용할 수 있는 모델을 알려주지 않았습니다. 이 Key의 계정에서 서비스가 개통되어 있는지 확인하세요."},
    "试一次截图翻译": {
        "zh-tw": "試一次截圖翻譯",
        "en": "Try a translation",
        "ja": "翻訳を試す",
        "ko": "번역 한 번 해 보기"},
    "按 {hotkey}，用鼠标把下面这段话框起来。": {
        "zh-tw": "按 {hotkey}，用滑鼠把下面這段話框起來。",
        "en": "Press {hotkey}, then drag a box round the text below with the mouse.",
        "ja": "{hotkey} を押して、下の文章をマウスで囲んでください。",
        "ko": "{hotkey}를 누른 다음, 아래 글을 마우스로 드래그해 선택하세요."},
    "（Esc 下面那个键）": {
        "zh-tw": "（Esc 下面那個鍵）",
        "en": " (the key below Esc)",
        "ja": "（Esc の下のキー）",
        "ko": " (Esc 아래 키)"},
    "这一步会真的翻译一次，用掉 Key 里极少的一点额度。译文出来后按 Esc 关掉它。": {
        "zh-tw": "這一步會真的翻譯一次，用掉 Key 裡極少的一點額度。譯文出來後按 Esc 關掉它。",
        "en": "This step makes one real translation, which uses a very small amount of what your key pays for. When the translation is there, press Esc to close it.",
        "ja": "この手順では実際に1回翻訳するので、Key の利用枠をごくわずかに使います。訳文が出たら Esc で閉じてください。",
        "ko": "이 단계에서는 실제로 한 번 번역하므로 Key의 사용량이 아주 조금 쓰입니다. 번역문이 나오면 Esc로 닫으세요."},
    "译文出来了。按 Esc 关掉它，再点“下一步”。": {
        "zh-tw": "譯文出來了。按 Esc 關掉它，再點「下一步」。",
        "en": "The translation is there. Press Esc to close it, then press Next.",
        "ja": "訳文が出ました。Esc で閉じて、「次へ」を押してください。",
        "ko": "번역문이 나왔습니다. Esc로 닫은 뒤 '다음'을 누르세요."},
    "这次没翻成。看看网络通不通，再框一次；还是不行就先点“跳过”。": {
        "zh-tw": "這次沒翻成。看看網路通不通，再框一次；還是不行就先點「跳過」。",
        "en": "That did not work. Check the network and select the text once more; if it still fails, press Skip for now.",
        "ja": "今回は翻訳できませんでした。ネットワークを確認して、もう一度囲んでください。それでもだめなら、ひとまず「スキップ」を押してください。",
        "ko": "이번에는 번역하지 못했습니다. 네트워크를 확인하고 다시 선택해 보세요. 그래도 안 되면 우선 '건너뛰기'를 누르세요."},
    "试一次输入框转换": {
        "zh-tw": "試一次輸入框轉換",
        "en": "Try a conversion",
        "ja": "入力欄の変換を試す",
        "ko": "입력창 변환 한 번 해 보기"},
    "在下面的框里点一下，再按 {hotkey}。里面的话可以改成你自己的。": {
        "zh-tw": "在下面的框裡點一下，再按 {hotkey}。裡面的話可以改成你自己的。",
        "en": "Click in the box below, then press {hotkey}. You can change the sentence to one of your own.",
        "ja": "下の欄をクリックしてから {hotkey} を押してください。中の文は自分の言葉に書き換えてもかまいません。",
        "ko": "아래 칸을 클릭한 다음 {hotkey}를 누르세요. 안의 문장은 원하는 대로 바꿔도 됩니다."},
    "换成哪种语言": {
        "zh-tw": "換成哪種語言",
        "en": "Convert into",
        "ja": "どの言語に変えますか",
        "ko": "어떤 언어로 바꿀까요"},
    "明天下午三点开会，别忘了带上周的报告。": {
        "zh-tw": "明天下午三點開會，別忘了帶上週的報告。",
        "en": "The meeting is at three tomorrow afternoon. Don't forget to bring last week's report.",
        "ja": "明日の午後3時に会議があります。先週のレポートを忘れずに持ってきてください。",
        "ko": "내일 오후 3시에 회의가 있습니다. 지난주 보고서를 잊지 말고 가져오세요."},
    "都好了": {
        "zh-tw": "都好了",
        "en": "All set",
        "ja": "準備ができました",
        "ko": "준비가 끝났습니다"},
    "引导先到这里": {
        "zh-tw": "引導先到這裡",
        "en": "That's it for now",
        "ja": "案内はここまでにします",
        "ko": "안내는 여기까지입니다"},
    "程序以后待在屏幕右下角、时间旁边的小图标里。看不到就点那个 ^ 小箭头。": {
        "zh-tw": "程式以後待在螢幕右下角、時間旁邊的小圖示裡。看不到就點那個 ^ 小箭頭。",
        "en": "From now on the program stays in the small icon next to the clock, at the bottom right of the screen. If you cannot see it, click the small ^ arrow there.",
        "ja": "これからは、画面右下の時計の横にある小さなアイコンの中にいます。見えないときは、そこの ^ の矢印をクリックしてください。",
        "ko": "이제 프로그램은 화면 오른쪽 아래, 시계 옆의 작은 아이콘에 머뭅니다. 보이지 않으면 거기 있는 ^ 화살표를 누르세요."},
    "截图翻译　{hotkey}": {
        "zh-tw": "截圖翻譯　{hotkey}",
        "en": "Translate a selection   {hotkey}",
        "ja": "範囲を選んで翻訳　{hotkey}",
        "ko": "영역 선택 번역   {hotkey}"},
    "输入框转换　{hotkey}": {
        "zh-tw": "輸入框轉換　{hotkey}",
        "en": "Convert an input box   {hotkey}",
        "ja": "入力欄の変換　{hotkey}",
        "ko": "입력창 변환   {hotkey}"},
    "右键那个小图标可以换语言、换 Key。": {
        "zh-tw": "右鍵那個小圖示可以換語言、換 Key。",
        "en": "Right-click that icon to change the languages or the key.",
        "ja": "そのアイコンを右クリックすると、言語や Key を変えられます。",
        "ko": "그 아이콘을 마우스 오른쪽 버튼으로 누르면 언어와 Key를 바꿀 수 있습니다."},
    "还没填 Key 的话，按快捷键时会请你填。右键那个小图标也可以填。": {
        "zh-tw": "還沒填 Key 的話，按快捷鍵時會請你填。右鍵那個小圖示也可以填。",
        "en": "If no key is filled in yet, you are asked for one when you press a hotkey. You can also fill it in by right-clicking that icon.",
        "ja": "Key がまだなら、ショートカットキーを押したときに入力を求められます。そのアイコンを右クリックして入力することもできます。",
        "ko": "아직 Key를 넣지 않았다면 단축키를 누를 때 입력하라는 창이 나옵니다. 그 아이콘을 마우스 오른쪽 버튼으로 눌러 넣을 수도 있습니다."},
}
