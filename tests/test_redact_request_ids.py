"""What names a request is left as it is when keys are masked: the number a service gives a failed request.

What a service says about a request that failed is shown and logged with anything like a key masked (e9c7eda,
6990e76). Long strings of hex were taken for keys too. The number many services and gateways give a request is such
a string ("request id: 2026120510152345abcdef...", "X-Request-Id: 3f2b8c1e..."), and it is what the user is asked
for when they write to the service about it. It was masked. (Found in a review of 6990e76, 2026-12-05.)

Now the string after a name for a request's number ("request id", "request_id", "requestId", "X-Request-Id",
"trace id") is left as it is. A key is masked as before, in the same line as well, and a string of hex with no
such name before it is masked as before.

Every string here is made up."""
from _app import APP  # noqa: F401

import redact

# 1 ---- a request's number after its name stays
for text in ("当前分组上游负载已饱和，请稍后再试 (request id: 20261205101523456789abcdef0123456789)",
             "X-Request-Id: 3f2b8c1e9a4d4e6f8b2a1c3d5e7f9a0b",
             '{"error": {"message": "Overloaded", "request_id": "9f86d081884c7d659a2feaa0c55ad015"}}',
             "requestId=0a1b2c3d4e5f60718293a4b5c6d7e8f90a1b2c3d",
             "trace id: 6b86b273ff34fce19d6b804eff5a3f5747ada4eaa22f1d49c01e52ddb7875b4b"):
    assert redact.redact(text) == text, "a request's number was masked: %r -> %r" % (text, redact.redact(text))
print("1 OK the number of a request after its name is left as it is")

# 2 ---- keys are masked as before, beside such a number as well
both = "Incorrect API key provided: sk-proj-Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z (request id: 20261205101523456789abcdef0123456789)"
out = redact.redact(both)
assert "Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z" not in out and "20261205101523456789abcdef0123456789" in out, out
for text in ("key 0123456789abcdef0123456789abcdef", "md5=d41d8cd98f00b204e9800998ecf8427e", "token: a1b2c3d4e5f6a7b8c9d0a1b2c3d4e5f6",
             "my password is Abc12345xyz", "request: 0123456789abcdef0123456789abcdef"):
    assert redact.redact(text) != text, "no longer masked: %r" % text
print("2 OK keys, hex with no such name before it, a password said are masked as before")

# 3 ---- a text that holds, of itself, what was put in for such a number while the rest was looked at (a nul, a
# number, a nul): it is said as it is. (It made an IndexError, or a number from elsewhere in the line was put there)
NUL = chr(0)
for text in ("a" + NUL + "5" + NUL + "b", NUL + "0" + NUL + " request id: 9f86d081884c7d659a2feaa0c55ad015",
             "request id: 9f86d081884c7d659a2feaa0c55ad015 " + NUL + "1" + NUL):
    assert redact.redact(text) == text, "%r -> %r" % (text, redact.redact(text))
out = redact.redact("request id: 9f86d081884c7d659a2feaa0c55ad015 " + NUL + "0" + NUL + " sk-proj-Ab3dEf6hIj9kLm2nOp5qRs8tUv1wXy4z")
assert out == "request id: 9f86d081884c7d659a2feaa0c55ad015 " + NUL + "0" + NUL + " sk-***", out
print("3 OK a text that holds what is put in for such a number meanwhile is said as it is")
print("ALL OK")
