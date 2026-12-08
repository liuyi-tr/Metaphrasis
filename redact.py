"""Mask API keys, access tokens and the like so they never reach the history file in clear text. (The same is done
to what a service says about a request that failed, before that is shown or logged: see translator._masked.)

What is known: keys that begin with a name; long strings of mixed letters and digits; long strings of hex; a
password said in a sentence. A key of a kind that is not known here is not masked."""
import re

# (regex, prefix length to keep): keep the prefix, replace the rest with ***
_PATTERNS = [
    (re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}"), 7),                    # Anthropic / Claude
    (re.compile(r"(?<![A-Za-z0-9])sk-(?:proj-)?[A-Za-z0-9_\-]{20,}"), 3),  # OpenAI and others
    (re.compile(r"(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])"), 4),  # AWS
    (re.compile(r"(?<![A-Za-z0-9])gh[pousr]_[A-Za-z0-9]{30,}"), 4),       # GitHub
    (re.compile(r"(?<![A-Za-z0-9])github_pat_[A-Za-z0-9_]{30,}"), 11),
    (re.compile(r"(?<![A-Za-z0-9])xox[abprs]-[A-Za-z0-9\-]{10,}"), 5),    # Slack
    (re.compile(r"(?<![A-Za-z0-9])AIza[0-9A-Za-z_\-]{30,}"), 4),          # Google
    (re.compile(r"(?i)(?<![A-Za-z0-9])Bearer\s+[A-Za-z0-9._\-]{20,}"), 7),
    (re.compile(r"(?<![A-Za-z0-9])[0-9a-f]{32}\.[A-Za-z0-9]{16,}(?![A-Za-z0-9])"), 0),  # 32 of hex, a dot, 16 more (one company's kind)
]
# 32 characters of hex or more by themselves, all small or all capital: the keys of several companies, the tokens of
# many tools (and a checksum, which nobody misses in a record). With a letter and a digit in it: a long number stays
_HEX = re.compile(r"(?<![A-Za-z0-9_\-])(?:[0-9a-f]{32,}|[0-9A-F]{32,})(?![A-Za-z0-9_\-])")
# a password said in a sentence: the word for it, "is" or a colon or "=", and six or more characters with a letter
# and a digit among them ("my password is ...", "密码：..."). One that is only spoken of ("the password is wrong",
# "token: 4096", "密码：至少八位") stays
_SAID = re.compile(
    r"(?i)(?P<head>(?<![A-Za-z])(?:pass(?:word|wd|phrase|code)|pwd|secret|token|api[ _\-]?key|access[ _\-]?key"
    r"|密码|密碼|口令|密钥|密鑰|金鑰|パスワード|暗証番号|비밀번호|암호)\s*(?:is|was|[:=：]|是|为|為)\s*[\"'“「]?)"
    r"(?P<value>[A-Za-z0-9!@#$%^&*_+\-.~]{6,})")


def _letter_and_digit(text):
    return any(c.isdigit() for c in text) and any(c.isalpha() for c in text)
# no fixed prefix but looks like a random key (mixed-case letters + digits, 32+ chars)
_LONG_TOKEN = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-]{32,}(?![A-Za-z0-9_\-])")
# second half of a key that OCR broke onto the next line
_TAIL = re.compile(r"^[A-Za-z0-9_\-]{12,}$")


def _random_looking(token):
    return (any(c.islower() for c in token) and any(c.isupper() for c in token)
            and any(c.isdigit() for c in token))


# The number a service or a gateway gives a request, after its name ("request id: …", "X-Request-Id: …", "trace id"):
# a long string of hex, and what the user is asked for when they write to the service about a failed request. It is
# left as it is (a key is not given under that name; the key of the settings is taken out of a service's words whole
# before this, translator._masked)
_REQUEST_ID = re.compile(r"(?i)(?<![A-Za-z])(?:x[-_ ]?)?(?:request|req|trace)[-_ ]?id[\"']?\s*[:=]\s*[\"']?(?P<id>[A-Za-z0-9_\-]{8,})")


def redact(text):
    lines = []
    previous_hit = False
    for line in text.split("\n"):
        original = line
        kept = []
        # (what stands for a number kept meanwhile is a character the line does not hold: a nul, a number and a nul
        # of the text itself are not taken for it)
        mark = next((c for c in map(chr, range(0xE000, 0xF900)) if c not in line), None)

        def keep_id(m):
            kept.append(m.group("id"))
            return m.group(0)[:m.start("id") - m.start(0)] + "%s%d%s" % (mark, len(kept) - 1, mark)
        if mark:
            line = _REQUEST_ID.sub(keep_id, line)
        for pattern, keep in _PATTERNS:
            line = pattern.sub(lambda m, k=keep: m.group(0)[:k] + "***", line)
        line = _LONG_TOKEN.sub(lambda m: "***" if _random_looking(m.group(0)) else m.group(0), line)
        line = _HEX.sub(lambda m: "***" if _letter_and_digit(m.group(0)) else m.group(0), line)
        line = _SAID.sub(lambda m: m.group("head") + "***" if _letter_and_digit(m.group("value")) else m.group(0), line)
        if kept:
            line = re.sub(mark + r"(\d+)" + mark, lambda m: kept[int(m.group(1))], line)
        hit = line != original
        stripped = original.strip()
        if not hit and previous_hit and _TAIL.match(stripped) and _random_looking(stripped):
            line, hit = original.replace(stripped, "***"), True
        previous_hit = hit and line.rstrip().endswith("***")
        lines.append(line)
    return "\n".join(lines)


def contains_secret(text):
    return redact(text) != text
