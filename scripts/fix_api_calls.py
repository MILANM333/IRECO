import sys, json, re, os, requests, time, random
sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW  = os.path.join(BASE,"data","raw")
PROC = os.path.join(BASE,"data","processed")
os.makedirs(PROC, exist_ok=True)

H_JSON = {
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

# ─── 1. Find correct RailYatri API params from full captured URL ───
print("=== FULL RAILYATRI API URL ===")
with open(os.path.join(RAW,"railyatri_captured.json"), encoding="utf-8") as f:
    captured = json.load(f)
for cap in captured:
    print(f"Full URL: {cap['url']}")
    # Also show what train data exists
    d = cap["data"]
    print(f"  Keys: {list(d.keys())}")
    # Look for actual trains (not just metadata keys)
    for k, v in d.items():
        if isinstance(v, list) and len(v) > 0:
            print(f"  d[{k!r}]: list({len(v)}) -> first={json.dumps(v[0], default=str)[:200]}")
        elif isinstance(v, dict) and len(v) > 0:
            print(f"  d[{k!r}]: dict keys={list(v.keys())[:8]}")
    print()

# ─── 2. Try with exact query params from the intercepted URL ───
print("=== REPLAY WITH EXACT INTERCEPTED PARAMS ===")
for cap in captured:
    full_url = cap["url"]
    pair = cap["pair"]
    try:
        r = requests.get(full_url, headers=H_JSON, timeout=20)
        d = r.json()
        print(f"Pair {pair}: HTTP {r.status_code}, success={d.get('success')}, status={d.get('status')}")
        # Find train list
        for k, v in d.items():
            if isinstance(v, list) and len(v) > 3:
                print(f"  d[{k!r}]: {len(v)} items -> first keys: {list(v[0].keys())[:12] if isinstance(v[0],dict) else type(v[0])}")
                if isinstance(v[0], dict):
                    print(f"  Sample: {json.dumps(v[0], default=str)[:400]}")
                break
    except Exception as e:
        print(f"  Error: {e}")

# ─── 3. Inspect NTES schedule HTML to extract real data ───
print()
print("=== NTES SCHEDULE HTML PARSE ===")
sch_file = os.path.join(RAW, "ntes_schedule_12951.html")
if os.path.exists(sch_file):
    with open(sch_file, encoding="utf-8", errors="ignore") as f:
        html = f.read()
    print(f"File size: {len(html)}")
    # Find station rows - look for table with schedule data
    rows = re.findall(r'<tr[^>]*>(.*?)</tr>', html, re.DOTALL|re.I)
    print(f"Table rows found: {len(rows)}")
    for row in rows[:10]:
        cells = re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', row, re.DOTALL|re.I)
        cleaned = [re.sub(r"<[^>]+>","",c).strip() for c in cells if c.strip()]
        if cleaned: print(f"  Row: {cleaned}")
    # Look for JSON data in HTML
    json_in_html = re.findall(r'(\{[^{}]{100,2000}\})', html)
    print(f"JSON-like blocks: {len(json_in_html)}")
    for j in json_in_html[:3]:
        print(f"  {j[:200]}")
    # Show first 3000 chars for visual inspection
    print("First 3000 chars:")
    print(html[:3000])
else:
    # Try delay file instead
    del_file = os.path.join(RAW, "ntes_delay_12951.html")
    if os.path.exists(del_file):
        with open(del_file, encoding="utf-8", errors="ignore") as f:
            html = f.read()
        print(f"Delay file size: {len(html)}")
        print(html[:3000])
    else:
        print("No NTES HTML files found in", RAW)
        print("Files:", os.listdir(RAW))

# ─── 4. Try NTES running endpoint as POST ───
print()
print("=== NTES POST ATTEMPT ===")
session = requests.Session()
# Warm up
session.get("https://enquiry.indianrail.gov.in/mntes/",
    headers={**H_JSON, "Accept":"text/html,*/*", "Referer":"https://www.google.com/"}, timeout=12)
print(f"  Cookies: {list(session.cookies.keys())}")

for tn in ["12951", "12301"]:
    # tr?opt=TrainRunning&subOpt=fullR needs POST based on 405 response
    url = f"https://enquiry.indianrail.gov.in/mntes/tr?opt=TrainRunning&subOpt=fullR&trainNo={tn}"
    try:
        r = session.post(url, data={"trainNo": tn, "opt":"TrainRunning","subOpt":"fullR"},
            headers={**H_JSON,"Accept":"text/html,*/*","Referer":"https://enquiry.indianrail.gov.in/mntes/",
                     "Sec-Fetch-Site":"same-origin","Content-Type":"application/x-www-form-urlencoded"},
            timeout=15)
        ct = r.headers.get("Content-Type","")
        print(f"  POST {tn}: HTTP {r.status_code}, CT={ct}, size={len(r.text)}")
        print(f"  Preview: {r.text[:400]}")
    except Exception as e:
        print(f"  POST {tn}: Error {e}")
