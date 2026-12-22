"""Checks a running TechFix site from the outside, as a guest. The guest is deleted at the end.

    python scripts/smoke.py http://localhost:3000
"""

import http.cookiejar
import json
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
call("POST", "/api/auth/guest")
try:
    for _ in range(400):  # the first start reads the samples, which takes a few minutes on a small server
        samples = call("GET", "/api/manuals")
        if all(m["status"] != "processing" for m in samples):
            break
        time.sleep(1)
    assert len(samples) == 3 and all(m["status"] == "ready" for m in samples), samples
    manual = next(m for m in samples if "AquaSpin" in m["title"])
    started = time.perf_counter()
    found = call("POST", f"/api/manuals/{manual['id']}/search", {"query": "water stays in the drum"})["results"]
    seconds = time.perf_counter() - started
    assert found[0]["page"] == 7, found[0]
    assert call("GET", f"/api/manuals/{manual['id']}/pages/7")[8:12] == b"WEBP"
finally:
    call("DELETE", "/api/auth/me")
print(f"OK: website, guest login, samples, search ({seconds:.1f}s) and page pictures work. Guided help is {'on' if health['guided_help'] else 'off'}.")
