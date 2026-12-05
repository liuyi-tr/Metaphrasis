"""The masking of keys in what is written to disk knows more kinds of key, and leaves what is no key alone.

With the history switched on (it is off unless the user turns it on), sources and translations are written to a
file, and what looks like a key in them is masked first (redact.redact). It knew the keys that begin with a name
(sk-ant-, sk-proj-, AKIA, ghp_ and so on) and long strings of mixed letters and digits. Not masked, tried with
made-up strings on 2026-12-04 (item "light 2" of an outside review of the program):
- a key of 32 characters of hex, a dot and 16 more (one company's kind)
- 32, 40 and 64 characters of hex by themselves (several companies' keys, and tokens of many tools)
- a password said in a sentence ("my password is ...", "密码：...")

Now these are masked too. What stays as it is: a number of many digits, an id with hyphens in it, a short piece
of hex (a colour, the short name of a commit), "token: 4096", a password that is only spoken of.

The same masking is used on what a service says about a failed request before that is shown or logged.

Every string here is made up."""
from _app import APP
import redact

HEX = "0123456789abcdef"


def masked(text, secret):
    out = redact.redact(text)
    for at in range(0, max(1, len(secret) - 7), 2):
        if secret[at:at + 8] in out:
            return False
    return True


# 1 ---- more kinds of key
kinds = {
    "32 of hex, a dot, 16 more": HEX * 2 + "." + "AbCdEfGhIjKlMnOp",
    "32 of hex": "9f8e7d6c5b4a39281706f5e4d3c2b1a0",
    "40 of hex": HEX * 2 + "01234567",
    "64 of hex": HEX * 4,
    "32 of hex in capitals": "9F8E7D6C5B4A39281706F5E4D3C2B1A0",
}
for what, secret in kinds.items():
    for around in ("the key is %s ok", "%s", "key=%s", "「%s」", "Authorization: %s\nnext line"):
        assert masked(around % secret, secret), "%s is not masked in %r" % (what, around % "<it>")
print("1 OK masked: %s" % ", ".join(kinds))

# 2 ---- a password said in a sentence
said = {
    "my password is Tr0ub4dor&3 for now": "Tr0ub4dor&3",
    "Password: hunter2go": "hunter2go",
    "the secret = s3cr3t-Value-99 was set": "s3cr3t-Value-99",
    "密码：Abc12345xyz，请妥善保管": "Abc12345xyz",
    "密碼是 Qw3rty-778899": "Qw3rty-778899",
    "api_key: 7h1s1sN0tAR3alK3y": "7h1s1sN0tAR3alK3y",
    "token=ab12cd34ef56gh78": "ab12cd34ef56gh78",
    "パスワード：Sakura2024pass": "Sakura2024pass",
    "비밀번호: Seoul2024pass": "Seoul2024pass",
}
for text, secret in said.items():
    assert masked(text, secret), "the password in %r is not masked: %r" % (text.replace(secret, "<it>"), redact.redact(text).replace(secret, "<IT>"))
    assert text.split(secret)[0][:6] in redact.redact(text), "the words before the password are gone: %r" % redact.redact(text)
print("2 OK a password said in a sentence is masked, the sentence stays (%d ways of saying it)" % len(said))

# 3 ---- what is no key stays
plain = [
    "The order number is 20261205000123456789012345678901 and it shipped.",          # 32 digits: a number
    "Request id 123e4567-e89b-12d3-a456-426614174000 failed.",                     # an id with hyphens
    "Fixed in commit 4d7aa8b and 23bbb8f1c2d3; the colour is #1a2b3c.",              # short pieces of hex
    "max_tokens: 4096, token: 4096, tokens = 16384",
    "Enter your password: at least 8 characters.",
    "密码：至少八位，包含字母和数字",
    "The password is wrong. Please try again.",
    "Your token has expired; sign in again to get a new one.",
    "C:/Program Files/Some App/bin/tool.exe --verbose",
    "https://example.com/docs/getting-started?lang=en",
    "deadbeef cafebabe 0000000000000000",                                            # 16 of hex at most
]
for text in plain:
    assert redact.redact(text) == text, "what is no key was changed:\n   %r\n-> %r" % (text, redact.redact(text))
print("3 OK left as they are: a long number, an id with hyphens, short hex, 'token: 4096', a password only spoken of, a path, an address")

# 4 ---- what was masked before is masked as before
before = {"sk-ant-TEST" + "AbCdEfGhIjKlMnOp0123": "sk-ant-***", "sk-proj-" + "AbCdEfGhIjKlMnOpQrStUvWx0123": "sk-***",
          "AKIA" + "ABCDEFGHIJKLMNOP": "AKIA***", "Bearer " + "abcdefghijklmnopqrstuvwxyz012345": "Bearer ***"}
for secret, shown in before.items():
    assert redact.redact("x " + secret + " y") == "x " + shown + " y", (shown, redact.redact("x " + secret + " y").replace(secret, "<it>"))
print("4 OK the kinds that were masked before are masked the same way")
print("ALL OK")
