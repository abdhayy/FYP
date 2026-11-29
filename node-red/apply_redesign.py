"""
Apply the dashboard redesign to a running Node-RED in one step.

  python apply_redesign.py                       (Node-RED on http://localhost:1880)
  python apply_redesign.py http://172.20.10.12:1880

What it does:
  1. Downloads your current flows and saves a backup (flows_backup_<time>.json).
  2. Replaces the dashboard nodes (pages, groups, gauges, texts, charts, FFT templates)
     with the versions in dashboard_redesign.json, matched by node id. Wiring is kept.
  3. Removes any extra GoPro video widget (fixes the "camera shows twice" problem).
  4. Deploys.
To undo: Menu > Import > select the backup file, or run:  python apply_redesign.py --restore <backup file>
"""
import json, sys, os, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
args = [a for a in sys.argv[1:] if not a.startswith("--")]
restore = "--restore" in sys.argv
url = next((a for a in args if a.startswith("http")), "http://localhost:1880").rstrip("/")

def call(method, path, body=None):
    req = urllib.request.Request(url + path, method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Node-RED-API-Version": "v1",
                                          "Node-RED-Deployment-Type": "full"})
    with urllib.request.urlopen(req, timeout=20) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt.strip() else None

if restore:
    backup = next(a for a in args if not a.startswith("http"))
    call("POST", "/flows", json.load(open(backup, encoding="utf-8")))
    print("Restored", backup); sys.exit()

current = call("GET", "/flows")
backup = os.path.join(HERE, time.strftime("flows_backup_%Y%m%d_%H%M%S.json"))
json.dump(current, open(backup, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print("Backup saved:", backup)

redesign = json.load(open(os.path.join(HERE, "dashboard_redesign.json"), encoding="utf-8"))
new_by_id = {n["id"]: n for n in redesign}

# the redesign's nodes live on the "FFT FYP 2 FLOW" tab; make sure it exists
tab_ids = {n["id"] for n in current if n.get("type") == "tab"}
if "9fc16b2558499c26" not in tab_ids:
    sys.exit("Could not find the 'FFT FYP 2 FLOW' tab (id 9fc16b2558499c26) - nothing changed.")

def is_extra_gopro(n):
    return (n.get("type") == "ui-template" and ":5050/video_feed" in (n.get("format") or "")
            and n["id"] not in new_by_id)

merged, replaced, removed = [], 0, 0
for n in current:
    if is_extra_gopro(n):
        removed += 1; continue
    if n["id"] in new_by_id:
        new = new_by_id.pop(n["id"])
        for k in ("x", "y", "z", "wires"):          # keep your position and wiring
            if k in n: new[k] = n[k]
        merged.append(new); replaced += 1
    else:
        merged.append(n)
merged.extend(new_by_id.values())

call("POST", "/flows", merged)
print(f"Done: {replaced} nodes restyled, {len(new_by_id)} added, {removed} duplicate camera widget(s) removed.")
print(f"Open {url}/dashboard/page2")
