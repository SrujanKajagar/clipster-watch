import json, os, pathlib, requests
from playwright.sync_api import sync_playwright

TOPIC = os.environ["NTFY_TOPIC"]   # set as a GitHub secret
HERE = pathlib.Path(__file__).parent
SITES = {   # name: (page, file that remembers its campaigns)
    "Clipster": ("https://www.clipster.com/discover", "seen.json"),
    "Content Rewards": ("https://contentrewards.com/c/discover", "seen_contentrewards.json"),
}
found = {}

def walk(x):
    if isinstance(x, dict):
        keys = " ".join(x).lower()
        name = x.get("title") or x.get("name")
        cid = x.get("id") or x.get("_id") or x.get("slug")
        if name and cid and any(w in keys for w in ("budget", "cpm", "payout", "reward", "rate")):
            found[str(cid)] = str(name)
        for v in x.values():
            walk(v)
    elif isinstance(x, list):
        for v in x:
            walk(v)

def on_response(r):
    if "json" in r.headers.get("content-type", ""):
        try:
            walk(r.json())
        except Exception:
            pass

def notify(title, message):
    requests.post(f"https://ntfy.sh/{TOPIC}", data=message.encode("utf-8"),
                  headers={"Title": title}, timeout=30).raise_for_status()

def check(browser, site, url, filename):
    found.clear()
    page = browser.new_page()
    page.on("response", on_response)
    try:
        response = page.goto(url, timeout=60000)
        for _ in range(8):          # scroll to load more
            page.wait_for_timeout(2000)
            page.mouse.wheel(0, 4000)
        status = response.status if response else "none"
        print(f"{site}: status {status}, page title: {page.title()!r}")
    finally:
        page.close()

    if not found:
        raise RuntimeError("no campaigns detected")

    seen_file = HERE / filename
    first_run = not seen_file.exists()
    seen = set() if first_run else set(json.loads(seen_file.read_text()))
    new = [n for i, n in found.items() if i not in seen]

    if first_run:
        notify(f"{site} watcher is running", f"Recorded {len(found)} existing campaigns")
    elif new:
        notify(f"New {site} campaign", "\n".join(new))

    seen_file.write_text(json.dumps(sorted(seen | set(found))))
    print(f"{site}: {len(found)} campaigns, {len(new)} new")
    for name in found.values():
        print(" -", name.encode("ascii", "replace").decode())

failed = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    for site, (url, filename) in SITES.items():
        try:
            check(browser, site, url, filename)
        except Exception as e:
            print(f"{site} failed: {e}")
            failed.append(site)
    browser.close()

if failed:
    raise SystemExit("Failed: " + ", ".join(failed))
