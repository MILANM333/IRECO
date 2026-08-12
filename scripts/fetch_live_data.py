"""
fetch_live_data.py
==================
Uses discovered real endpoints from mntes.js + RailYatri page source.
  A. NTES internal endpoints (tr?opt=TrainRunning, q?opt=AverageDelay)
  B. RailYatri /booking/trains-between-stations (Playwright XHR intercept)
"""
import os, sys, re, json, time, random, requests
import pandas as pd
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW  = os.path.join(BASE, "data", "raw");  os.makedirs(RAW,  exist_ok=True)
PROC = os.path.join(BASE, "data", "processed"); os.makedirs(PROC, exist_ok=True)

CORRIDOR = ["NDLS","GZB","ALJN","TDL","ETW","CNB"]
DIST     = {"NDLS":0.0,"GZB":25.6,"ALJN":155.6,"TDL":210.6,"ETW":300.6,"CNB":440.0}
NAMES    = {"NDLS":"New Delhi","GZB":"Ghaziabad","ALJN":"Aligarh Junction",
            "TDL":"Tundla Junction","ETW":"Etawah","CNB":"Kanpur Central"}
PRI      = {"RAJDHANI":10,"TEJAS":10,"SHATABDI":8,"DURONTO":8,
            "SUPERFAST":5,"PASSENGER":3,"MEMU":3,"DEMU":3,"FREIGHT":1}

CHROME_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"
BASE_HEADERS = {
    "User-Agent": CHROME_UA,
    "Sec-Ch-Ua": '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
    "Sec-Ch-Ua-Mobile": "?0", "Sec-Ch-Ua-Platform": '"Windows"',
    "Accept-Language": "en-IN,en-GB;q=0.9,en-US;q=0.8",
    "Accept-Encoding": "gzip, deflate, br", "DNT": "1",
    "Connection": "keep-alive",
}

def detect_priority(name):
    nu = (name or "").upper()
    for kw, w in PRI.items():
        if kw in nu: return kw.title(), w
    if any(k in nu for k in ["EXP","EXPRESS","MAIL"]): return "Superfast", 5
    return "Passenger", 3

def to_min(v):
    if v is None or str(v).strip() in ("None","--","null",""): return None
    s = str(v).strip()
    if ":" in s:
        try: p=s.split(":"); return int(p[0])*60+int(p[1])
        except: return None
    try: return int(float(s))
    except: return None

# ─────────────────────────────────────────────────
# A. NTES — discovered endpoints from mntes.js
# ─────────────────────────────────────────────────
NTES_BASE = "https://enquiry.indianrail.gov.in/mntes/"

NTES_ENDPOINTS = {
    "running":  "tr?opt=TrainRunning&subOpt=fullR&trainNo=",
    "schedule": "q?opt=TrainServiceSchedulePop&subOpt=show&trainNo=",
    "delay":    "q?opt=AverageDelay&subOpt=pop&trainNo=",
}

TOP_TRAINS = ["12951","12301","12302","12307","12003","12004",
              "12309","12310","12311","12312","12424","12423",
              "12439","12440","12453","12454"]

def scrape_ntes_endpoints():
    print("\n[A] NTES discovered endpoints scrape...")
    session = requests.Session()

    # Warm-up to get JSESSIONID + TS tokens
    warmup = session.get(NTES_BASE, headers={**BASE_HEADERS, "Referer":"https://www.google.com/"}, timeout=15)
    print(f"  Warm-up: HTTP {warmup.status_code}, cookies: {list(session.cookies.keys())}")
    time.sleep(random.uniform(0.8, 1.3))

    all_results = {}
    for tn in TOP_TRAINS:
        train_data = {}
        for ep_name, ep_path in NTES_ENDPOINTS.items():
            url = NTES_BASE + ep_path + tn
            try:
                r = session.get(url, headers={
                    **BASE_HEADERS,
                    "Referer": NTES_BASE,
                    "Sec-Fetch-Site": "same-origin",
                    "Sec-Fetch-Mode": "navigate",
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                }, timeout=15)

                ct = r.headers.get("Content-Type","")
                txt = r.text.strip()
                if txt.startswith("{") or txt.startswith("["):
                    train_data[ep_name] = {"status":"json", "data": r.json()}
                    print(f"  {tn}/{ep_name}: JSON ({len(txt)} chars)")
                elif txt.startswith("<") and len(txt) > 200:
                    # HTML fragment — save for parsing
                    train_data[ep_name] = {"status":"html", "size": len(txt), "preview": txt[:300]}
                    print(f"  {tn}/{ep_name}: HTML fragment ({len(txt)} chars)")
                    # Save raw HTML
                    p = os.path.join(RAW, f"ntes_{ep_name}_{tn}.html")
                    with open(p,"w",encoding="utf-8") as f: f.write(txt)
                else:
                    print(f"  {tn}/{ep_name}: HTTP {r.status_code} empty/unknown")
            except Exception as e:
                print(f"  {tn}/{ep_name}: ERROR {e}")
            time.sleep(random.uniform(0.3, 0.6))

        if train_data:
            all_results[tn] = train_data
        time.sleep(random.uniform(0.5, 1.0))

    out = os.path.join(RAW, "ntes_all_endpoints.json")
    with open(out,"w",encoding="utf-8") as f: json.dump(all_results, f, indent=2)
    print(f"  Saved NTES results -> {out}")
    return all_results

# ─────────────────────────────────────────────────
# B. RailYatri — Playwright intercept on correct URL
# Page: /booking/trains-between-stations?device_type_id=6&from_code=ndls&...
# ─────────────────────────────────────────────────
RY_CORRIDOR_PAIRS = [
    ("ndls","new-delhi","cnb","kanpur-central"),
    ("cnb","kanpur-central","ndls","new-delhi"),
    ("ndls","new-delhi","aljn","aligarh-junction"),
]

def scrape_railyatri_playwright():
    print("\n[B] RailYatri Playwright XHR intercept...")
    captured_apis = []
    all_train_rows = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=[
            "--no-sandbox","--disable-blink-features=AutomationControlled"
        ])
        context = browser.new_context(
            user_agent=CHROME_UA,
            locale="en-IN", timezone_id="Asia/Kolkata",
            viewport={"width":1440,"height":900},
            extra_http_headers={"Accept-Language":"en-IN,en;q=0.9","DNT":"1"},
        )
        context.add_init_script("""
            Object.defineProperty(navigator,'webdriver',{get:()=>undefined});
            window.chrome={runtime:{}};
        """)

        for from_code, from_name, to_code, to_name in RY_CORRIDOR_PAIRS:
            page = context.new_page()
            pair_captured = []

            def handle_response(response):
                url = response.url
                ct  = response.headers.get("content-type","")
                # Catch JSON responses that look like train data
                if ("json" in ct or "javascript" in ct) and any(
                    k in url for k in ["train","schedule","between","tbs","journey","search"]
                ):
                    try:
                        body = response.json()
                        if body and isinstance(body, (dict,list)):
                            entry = {"url":url,"pair":f"{from_code}->{to_code}","data":body}
                            pair_captured.append(entry)
                            captured_apis.append(entry)
                            print(f"  Captured: {url[:80]}")
                    except:
                        pass

            page.on("response", handle_response)

            url = (f"https://www.railyatri.in/booking/trains-between-stations"
                   f"?device_type_id=6&from_code={from_code}&from_name={from_name}"
                   f"&to_code={to_code}&to_name={to_name}")
            print(f"\n  Loading: {from_code.upper()}->{to_code.upper()} ...")
            try:
                page.goto(url, timeout=40000, wait_until="domcontentloaded")
                page.wait_for_timeout(6000)  # wait for XHR to fire

                # Also try scrolling to trigger lazy-load
                page.evaluate("window.scrollTo(0, document.body.scrollHeight/2)")
                page.wait_for_timeout(3000)

                # Try extracting from page HTML (hydration)
                data = page.evaluate("""() => {
                    // Try __PRELOADED_STATE__ or similar
                    for (let key of ['__PRELOADED_STATE__','__INITIAL_STATE__','__data','__APP_STATE__']) {
                        if (window[key]) return {source: key, data: window[key]};
                    }
                    // Try Next.js
                    let nd = document.getElementById('__NEXT_DATA__');
                    if (nd) {
                        try { return {source:'__NEXT_DATA__', data: JSON.parse(nd.textContent)}; }
                        catch(e){}
                    }
                    // Try finding train count text on page
                    let body = document.body.innerText;
                    let m = body.match(/(\\d+)\\s*trains?\\s*found/i);
                    return {source:'page_text', train_count_text: m ? m[0] : null,
                            title: document.title};
                }""")
                print(f"  Page eval: {json.dumps(data, default=str)[:200]}")

            except Exception as e:
                print(f"  Load warning: {e}")

            # Parse captured train data
            for cap in pair_captured:
                d = cap["data"]
                trains = []
                if isinstance(d, dict):
                    trains = (d.get("train_list") or d.get("trains") or
                              d.get("data",{}).get("train_list",[]) or
                              d.get("result",[]) or [])
                elif isinstance(d, list):
                    trains = d
                for t in trains:
                    if not isinstance(t, dict): continue
                    tn    = str(t.get("train_number",t.get("trainNumber",t.get("number",""))))
                    tname = t.get("train_name",t.get("trainName",t.get("name","")))
                    if not tn: continue
                    tt, w = detect_priority(tname)
                    for stop in t.get("station_list", t.get("stops", t.get("schedule",[]))):
                        sc = str(stop.get("station_code",stop.get("stationCode",""))).upper()
                        if sc not in CORRIDOR: continue
                        all_train_rows.append({
                            "train_number": tn, "train_name": tname,
                            "train_type": tt, "priority_weight": w,
                            "direction": cap["pair"],
                            "station_code": sc, "station_name": NAMES.get(sc,sc),
                            "distance_from_ndls_km": DIST.get(sc,0),
                            "scheduled_arrival_min":   to_min(stop.get("arrival",stop.get("arr"))),
                            "scheduled_departure_min": to_min(stop.get("departure",stop.get("dep"))),
                            "data_source": "RailYatri-2026 (Playwright XHR)",
                        })

            page.close()
            time.sleep(random.uniform(2, 3))

        context.close()
        browser.close()

    # Save captured APIs for inspection
    out_raw = os.path.join(RAW, "railyatri_captured.json")
    with open(out_raw,"w",encoding="utf-8") as f: json.dump(captured_apis, f, indent=2)
    print(f"\n  Saved {len(captured_apis)} captured API responses -> {out_raw}")

    df = pd.DataFrame(all_train_rows)
    if not df.empty:
        out = os.path.join(PROC, "train_paths_railyatri.csv")
        df.to_csv(out, index=False)
        n = df["train_number"].nunique()
        print(f"  Saved {n} trains, {len(df)} stop-rows -> {out}")
    else:
        print("  No train rows extracted from XHR (inspect railyatri_captured.json)")
    return df

# ─────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────
if __name__ == "__main__":
    print("="*60)
    print(" IRECO Live Data Fetch — Targeted endpoints")
    print("="*60)

    ntes_results = scrape_ntes_endpoints()
    df_ry        = scrape_railyatri_playwright()

    print("\n=== SUMMARY ===")
    ntes_out = os.path.join(RAW,"ntes_all_endpoints.json")
    if os.path.exists(ntes_out):
        with open(ntes_out) as f: n=json.load(f)
        print(f"  NTES: {len(n)} trains scraped across 3 endpoints")
    ry_out = os.path.join(PROC,"train_paths_railyatri.csv")
    if os.path.exists(ry_out):
        df=pd.read_csv(ry_out)
        print(f"  RailYatri: {df['train_number'].nunique()} trains, {len(df)} stop-rows")
    else:
        print("  RailYatri: check data/raw/railyatri_captured.json")
