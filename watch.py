import json, os, pathlib, requests
from playwright.sync_api import sync_playwright

TOPIC = os.environ["NTFY_TOPIC"]   # set as a GitHub secret
SEEN = pathlib.Path(__file__).with_name("seen.json")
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

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page()
    page.on("response", on_response)
    page.goto("https://www.clipster.com/discover", timeout=60000)
    for _ in range(8):              # scroll to load more
        page.wait_for_timeout(2000)
        page.mouse.wheel(0, 4000)
    browser.close()

if not found:
    raise SystemExit("No campaigns detected - the script needs adjusting")

first_run = not SEEN.exists()
seen = set() if first_run else set(json.loads(SEEN.read_text()))
new = [n for i, n in found.items() if i not in seen]

if first_run:
    notify("Clipster watcher is running", f"Recorded {len(found)} existing campaigns")
elif new:
    notify("New Clipster campaign", "\n".join(new))

SEEN.write_text(json.dumps(sorted(seen | set(found))))
print(f"{len(found)} campaigns, {len(new)} new")
for name in found.values():
    print(" -", name.encode("ascii", "replace").decode())
