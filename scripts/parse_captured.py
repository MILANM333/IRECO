import sys, json, re, os, requests, time, random
sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW  = os.path.join(BASE,"data","raw")
PROC = os.path.join(BASE,"data","processed")
os.makedirs(PROC, exist_ok=True)

# ─── 1. Inspect RailYatri captured.json ───
print("=== RAILYATRI CAPTURED DATA ===")
with open(os.path.join(RAW,"railyatri_captured.json"), encoding="utf-8") as f:
    captured = json.load(f)

print(f"Total captured entries: {len(captured)}")
for i, cap in enumerate(captured):
    print(f"\nEntry {i}: pair={cap.get('pair')} url={cap['url'][:90]}")
    d = cap["data"]
    if isinstance(d, dict):
        print(f"  Top-level keys: {list(d.keys())[:15]}")
        # Try to find train list
        for k in ["train_list","trains","data","result","trainList","trainsList","between"]:
            if k in d:
                v = d[k]
                if isinstance(v, list) and len(v) > 0:
                    print(f"  d['{k}']: list of {len(v)} items")
                    print(f"  First item keys: {list(v[0].keys())[:15] if isinstance(v[0],dict) else type(v[0])}")
                    if isinstance(v[0], dict):
                        print(f"  Sample: {json.dumps(v[0], default=str)[:300]}")
                    break
                elif isinstance(v, dict):
                    print(f"  d['{k}']: dict with keys {list(v.keys())[:10]}")
    elif isinstance(d, list):
        print(f"  List of {len(d)} items")
        if d and isinstance(d[0], dict):
            print(f"  First item keys: {list(d[0].keys())[:15]}")

# ─── 2. Try the discovered API directly with requests ───
print()
print("=== DIRECT TRAINTICKETAPI CALL ===")
# Extract the actual URL from captured
if captured:
    api_url_base = captured[0]["url"]
    # Strip query string to understand the base
    api_base = api_url_base.split("?")[0]
    print(f"Real API base: {api_base}")

    # Try calling it directly (now we know the real URL)
    H = {
        "User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Accept":"application/json, text/plain, */*",
        "Accept-Language":"en-IN,en;q=0.9",
        "Referer":"https://www.railyatri.in/",
        "Origin":"https://www.railyatri.in",
        "Sec-Fetch-Site":"same-site",
        "Sec-Fetch-Mode":"cors",
        "Sec-Fetch-Dest":"empty",
        "Sec-Ch-Ua":'"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
        "Sec-Ch-Ua-Mobile":"?0",
        "Sec-Ch-Ua-Platform":'"Windows"',
    }
    # Try NDLS->CNB directly
    test_url = f"{api_base}?from_station_code=NDLS&to_station_code=CNB&pax_count=1&class=SL"
    print(f"Trying: {test_url}")
    try:
        r = requests.get(test_url, headers=H, timeout=15)
        ct = r.headers.get("Content-Type","")
        print(f"  HTTP {r.status_code}, CT={ct}")
        if "json" in ct:
            d = r.json()
            print(f"  Keys: {list(d.keys())[:10]}")
            print(f"  Preview: {json.dumps(d, default=str)[:500]}")
    except Exception as e:
        print(f"  Error: {e}")

# ─── 3. Inspect __NEXT_DATA__ from captured XHR ───
print()
print("=== NEXT_DATA STRUCTURE WALK ===")
# The __NEXT_DATA__ is in data.props.pageProps
for cap in captured:
    d = cap["data"]
    if isinstance(d, dict) and "props" in d:
        pp = d.get("props",{}).get("pageProps",{})
        print(f"Pair {cap.get('pair')}: pageProps keys = {list(pp.keys())[:15]}")
        # Walk every key to find train list
        def find_trains(obj, depth=0, path=""):
            if depth > 6: return
            if isinstance(obj, list) and len(obj) > 2:
                if isinstance(obj[0], dict) and any(k in obj[0] for k in ["train_number","trainNumber","train_no","number"]):
                    print(f"  FOUND train list at {path}: {len(obj)} trains")
                    print(f"  First train keys: {list(obj[0].keys())[:15]}")
                    print(f"  Sample: {json.dumps(obj[0], default=str)[:400]}")
                    return
            if isinstance(obj, dict):
                for k, v in obj.items():
                    find_trains(v, depth+1, f"{path}.{k}")
        find_trains(pp, 0, "pageProps")
        break  # Just first entry to understand structure

# ─── 4. Check NTES mntes.js for POST parameters ───
print()
print("=== NTES POST PARAMETERS (from mntes.js) ===")
mntes_path = os.path.join(RAW, "mntes.js")
if os.path.exists(mntes_path):
    with open(mntes_path, encoding="utf-8") as f:
        js = f.read()
    # Find POST calls and their data params
    posts = re.findall(r'(?:type|method)\s*:\s*["\']POST["\'].*?(?=\}|\n\n)', js, re.DOTALL)
    print(f"Found {len(posts)} POST patterns")
    for i, p in enumerate(posts[:5]):
        print(f"  POST {i}: {p[:300]}")
    # Find all $.ajax blocks
    ajax_blocks = re.findall(r'\$\.ajax\s*\(\s*\{[^}]{50,500}\}', js, re.DOTALL)
    for ab in ajax_blocks[:6]:
        print(f"\n  Ajax block:\n  {ab[:400]}")
    # Find all data: { } patterns
    data_params = re.findall(r'data\s*:\s*\{([^}]{10,200})\}', js)
    for dp in data_params[:8]:
        print(f"  data param: {dp[:150]}")
