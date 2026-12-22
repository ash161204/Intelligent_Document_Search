"""Checks a running TechFix site from the outside, using a temporary account that is deleted at the end.

    python scripts/smoke.py http://localhost:3000
"""

import http.cookiejar
import json
import secrets
import sys
import time
import urllib.request

base = sys.argv[1].rstrip("/")
browser = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))


def call(method: str, path: str, body: dict | None = None):
    request = urllib.request.Request(base + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json"})
    with browser.open(request, timeout=90) as response:
        data = response.read()
        return json.loads(data) if data and "json" in response.headers.get("Content-Type", "") else data


assert b"<title>TechFix" in call("GET", "/"), "the website isn't served"
assert b"<title>TechFix" in call("GET", "/manuals/some-page"), "page addresses don't open the website"
health = call("GET", "/api/health")
assert health["status"] == "ok"
call("POST", "/api/auth/signup", {"email": f"smoke-{secrets.token_hex(6)}@example.com", "password": secrets.token_urlsafe(16)})
try:
    manual = call("POST", "/api/manuals/sample")
    for _ in range(120):
        if (state := call("GET", f"/api/manuals/{manual['id']}"))["status"] != "processing":
            break
        time.sleep(1)
    assert state["status"] == "ready", state
    started = time.perf_counter()
    found = call("POST", f"/api/manuals/{manual['id']}/search", {"query": "water stays in the drum"})["results"]
    seconds = time.perf_counter() - started
    assert found[0]["page"] == 7, found[0]
    assert call("GET", f"/api/manuals/{manual['id']}/pages/7")[8:12] == b"WEBP"
finally:
    call("DELETE", "/api/auth/me")
print(f"OK: website, login, upload, search ({seconds:.1f}s) and page pictures work. Guided help is {'on' if health['guided_help'] else 'off'}.")
