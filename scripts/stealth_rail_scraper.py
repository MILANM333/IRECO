"""
stealth_rail_scraper.py  v2
============================
Pricehop stealth techniques applied to Indian Railways data.

Fixes in v2:
  - stealth_headers() bug fixed (extra_headers kwarg removed)
  - RailYatri: use Playwright network interception to capture real API endpoint
  - NTES: cookie injection corrected, use harvested JSESSIONID + TS cookies
  - etrain.info: Playwright table extractor (installs chromium first)
"""

import os, sys, json, re, time, random
import requests, pandas as pd
from datetime import datetime

sys.stdout.reconfigure(encoding="utf-8")

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW  = os.path.join(BASE, "data", "raw")
PROC = os.path.join(BASE, "data", "processed")
os.makedirs(RAW, exist_ok=True)
os.makedirs(PROC, exist_ok=True)

# ─────────────────────────────────────────────────────────────
# STEALTH PROFILES  (from stealth-fetch.ts)
# ─────────────────────────────────────────────────────────────
STEALTH_PROFILES = [
    {   # Chrome / Windows
        "User-Agent":        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
        "Sec-Ch-Ua":         '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
        "Sec-Ch-Ua-Mobile":  "?0",
        "Sec-Ch-Ua-Platform":'"Windows"',
        "Accept":            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    },
    {   # Chrome / macOS
        "User-Agent":        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Sec-Ch-Ua":         '"Chromium";v="124", "Google Chrome";v="124", "Not-A.Brand";v="99"',
        "Sec-Ch-Ua-Mobile":  "?0",
        "Sec-Ch-Ua-Platform":'"macOS"',
        "Accept":            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    },
    {   # Edge / Windows
        "User-Agent":        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
        "Sec-Ch-Ua":         '"Microsoft Edge";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
        "Sec-Ch-Ua-Mobile":  "?0",
        "Sec-Ch-Ua-Platform":'"Windows"',
        "Accept":            "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    },
    {   # Firefox — no Sec-Ch-Ua (correct!)
        "User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
        "Accept":    "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    },
    {   # Safari — no Sec-Ch-Ua (correct!)
        "User-Agent":"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
        "Accept":    "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    },
]

REFERERS = [
    "https://www.google.com/",
    "https://www.bing.com/",
    "https://duckduckgo.com/",
    "https://www.irctc.co.in/",
    "https://railyatri.in/",
]

def build_headers(profile: dict, referer: str = None, extra: dict = None) -> dict:
    """Assemble a cohesive browser header set from a profile dict."""
    h = {
        **profile,
        "Accept-Language":           "en-IN,en-GB;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding":           "gzip, deflate, br",
        "DNT":                       "1",
        "Upgrade-Insecure-Requests": "1",
        "Sec-Fetch-Dest":            "document",
        "Sec-Fetch-Mode":            "navigate",
        "Sec-Fetch-Site":            "none",
        "Sec-Fetch-User":            "?1",
        "Connection":                "keep-alive",
        "Cache-Control":             "max-age=0",
        "Referer":                   referer or random.choice(REFERERS),
    }
    if extra:
        h.update(extra)
    return h

def stealth_get(session: requests.Session, url: str,
                jitter_ms: int = 400, referer: str = None,
                extra: dict = None) -> requests.Response:
    """Human-jittered GET with cohesive stealth headers."""
    if jitter_ms:
        time.sleep(random.uniform(0.1, jitter_ms / 1000))
    profile  = random.choice(STEALTH_PROFILES)
    headers  = build_headers(profile, referer=referer, extra=extra)
    return session.get(url, headers=headers, timeout=20)

# ─────────────────────────────────────────────────────────────
# CORRIDOR CONFIG
# ─────────────────────────────────────────────────────────────
CORRIDOR     = ["NDLS","GZB","ALJN","TDL","ETW","CNB"]
DIST         = {"NDLS":0.0,"GZB":25.6,"ALJN":155.6,"TDL":210.6,"ETW":300.6,"CNB":440.0}
NAMES        = {"NDLS":"New Delhi","GZB":"Ghaziabad","ALJN":"Aligarh Junction",
                "TDL":"Tundla Junction","ETW":"Etawah","CNB":"Kanpur Central"}
PRI          = {"RAJDHANI":10,"TEJAS":10,"SHATABDI":8,"DURONTO":8,
                "SUPERFAST":5,"PASSENGER":3,"MEMU":3,"DEMU":3,"FREIGHT":1,"GOODS":1}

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

# ─────────────────────────────────────────────────────────────
# SOURCE A: RailYatri — Playwright network interception
# Load the real page, capture the actual XHR/fetch API call
# the browser makes, then replay it with our stealth headers.
# (mirrors GhostBrowserService intercept pattern)
# ─────────────────────────────────────────────────────────────

def find_railyatri_api_via_playwright(src="NDLS", dst="CNB"):
    """
    Open RailYatri trains-between-stations page in Playwright,
    intercept all network requests, find the one returning train JSON.
    Returns (api_url, response_json) or (None, None).
    """
    print(f"\n[A1] Playwright network intercept: RailYatri {src}->{dst}")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  Playwright not installed yet — skipping intercept.")
        return None, None

    captured = []

    with sync_playwright() as p:
        profile = random.choice(STEALTH_PROFILES[:3])
        browser = p.chromium.launch(headless=True, args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
        ])
        context = browser.new_context(
            user_agent=profile["User-Agent"],
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            viewport={"width": 1366, "height": 768},
            extra_http_headers={"Accept-Language": "en-IN,en;q=0.9", "DNT": "1"},
        )
        # Hide webdriver fingerprint (mirrors ghost_browser_service.dart init script)
        context.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
            window.chrome = {runtime: {}};
        """)

        page = context.new_page()

        # Intercept all API responses
        def on_response(response):
            url = response.url
            ct  = response.headers.get("content-type", "")
            if "json" in ct and any(k in url for k in ["train","station","schedule","between","timetable"]):
                try:
                    body = response.json()
                    if body:
                        captured.append({"url": url, "data": body})
                        print(f"  Captured JSON from: {url[:90]}")
                except:
                    pass

        page.on("response", on_response)

        # Visit the page
        url = f"https://www.railyatri.in/trains-between-stations?from_station={src}&to_station={dst}"
        print(f"  Loading: {url}")
        try:
            page.goto(url, timeout=30000, wait_until="networkidle")
            page.wait_for_timeout(4000)  # wait for XHR calls to complete
        except Exception as e:
            print(f"  Page load warning: {e}")

        context.close()
        browser.close()

    # Save all captured calls for inspection
    if captured:
        out = os.path.join(RAW, "railyatri_intercepted_apis.json")
        with open(out, "w", encoding="utf-8") as f:
            json.dump(captured, f, indent=2)
        print(f"  Saved {len(captured)} intercepted API responses -> {out}")
        # Find the one most likely to have train list
        for c in captured:
            d = c["data"]
            trains = (d.get("train_list") or d.get("trains") or
                      d.get("data",{}).get("train_list",[]) if isinstance(d,dict) else [])
            if trains:
                return c["url"], c["data"]
        # Return first captured if none match
        return captured[0]["url"], captured[0]["data"]
    else:
        print("  No JSON API calls captured.")
        return None, None


def build_train_rows(trains, direction):
    rows = []
    for t in trains:
        if not isinstance(t, dict): continue
        tn    = str(t.get("train_number", t.get("trainNumber", t.get("number",""))))
        tname = t.get("train_name", t.get("trainName", t.get("name","")))
        if not tn: continue
        stops = t.get("station_list", t.get("stops", t.get("schedule",[])))
        tt, w = detect_priority(tname)
        for stop in stops:
            sc = str(stop.get("station_code", stop.get("stationCode",""))).upper()
            if sc not in CORRIDOR: continue
            rows.append({
                "train_number":            tn,
                "train_name":              tname,
                "train_type":              tt,
                "priority_weight":         w,
                "direction":               direction,
                "station_code":            sc,
                "station_name":            NAMES.get(sc, sc),
                "distance_from_ndls_km":   DIST.get(sc, 0),
                "scheduled_arrival_min":   to_min(stop.get("arrival", stop.get("arr"))),
                "scheduled_departure_min": to_min(stop.get("departure", stop.get("dep"))),
                "data_source":             "RailYatri-2026 (Playwright-intercepted)",
            })
    return rows


def scrape_railyatri():
    api_url, data = find_railyatri_api_via_playwright("NDLS", "CNB")
    all_rows = []
    if data:
        trains = []
        if isinstance(data, dict):
            trains = (data.get("train_list") or data.get("trains") or
                      data.get("data",{}).get("train_list",[]) or [])
        elif isinstance(data, list):
            trains = data
        print(f"  Found {len(trains)} trains from intercepted API")
        all_rows = build_train_rows(trains, "NDLS_to_CNB")

        if api_url:
            # Now replay the real URL with stealth headers for other pairs
            session = requests.Session()
            for src, dst in [("CNB","NDLS"), ("GZB","CNB")]:
                replay_url = api_url.replace("NDLS", src).replace("CNB", dst)
                try:
                    r = stealth_get(session, replay_url, jitter_ms=800,
                                    referer="https://www.railyatri.in/")
                    if r.status_code == 200 and "json" in r.headers.get("Content-Type",""):
                        d2 = r.json()
                        t2 = (d2.get("train_list") or d2.get("trains") or [])
                        print(f"  Replay {src}->{dst}: {len(t2)} trains")
                        all_rows += build_train_rows(t2, f"{src}_to_{dst}")
                except Exception as e:
                    print(f"  Replay error: {e}")

    df = pd.DataFrame(all_rows)
    if not df.empty:
        out = os.path.join(PROC, "train_paths_railyatri.csv")
        df.to_csv(out, index=False)
        n = df["train_number"].nunique()
        print(f"  Saved {n} trains, {len(df)} stop-rows -> {out}")
    else:
        print("  No RailYatri data captured — DataMeet 2016 remains as fallback.")
    return df


# ─────────────────────────────────────────────────────────────
# SOURCE B: NTES — fixed cookie injection
# Cookie harvest worked: JSESSIONID + TS* tokens obtained.
# Now fix the header function call and inject them properly.
# ─────────────────────────────────────────────────────────────

def scrape_ntes_with_cookies(train_number="12951"):
    print(f"\n[B] NTES cookie-harvest + inject for train {train_number}...")
    session = requests.Session()

    # Step 1: Warm-up to harvest real session cookies
    warmup_urls = [
        "https://enquiry.indianrail.gov.in/mntes/",
        "https://www.indianrailways.gov.in/",
    ]
    for wurl in warmup_urls:
        try:
            r = stealth_get(session, wurl, jitter_ms=600, referer="https://www.google.com/")
            cookies_got = list(session.cookies.keys())
            print(f"  Warm-up {wurl[:55]}: HTTP {r.status_code}  cookies={cookies_got}")
            time.sleep(random.uniform(0.8, 1.5))
        except Exception as e:
            print(f"  Warm-up failed: {e}")

    # Step 2: Inject cookies into API call via session (session carries them automatically)
    ntes_endpoints = [
        f"https://enquiry.indianrail.gov.in/mntes/q?OptType=N&strTrainNo={train_number}&action=getTrainRunningDetails",
        f"https://enquiry.indianrail.gov.in/mntes/q?OptType=N&strTrainNo={train_number}",
    ]
    for endpoint in ntes_endpoints:
        try:
            r = stealth_get(
                session, endpoint,
                jitter_ms=500,
                referer="https://enquiry.indianrail.gov.in/mntes/",
                extra={"Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "navigate"}
            )
            print(f"  NTES {endpoint[:70]}: HTTP {r.status_code}")
            print(f"  Content-Type: {r.headers.get('Content-Type','?')}")
            preview = r.text[:400].replace("\n"," ")
            print(f"  Preview: {preview}")

            if r.status_code == 200:
                txt = r.text.strip()
                if txt.startswith("{") or txt.startswith("["):
                    data = r.json()
                    out = os.path.join(RAW, f"ntes_live_{train_number}.json")
                    with open(out,"w") as f: json.dump(data, f, indent=2)
                    print(f"  SUCCESS — JSON saved -> {out}")
                    return data
                else:
                    out = os.path.join(RAW, f"ntes_html_{train_number}.html")
                    with open(out,"w",encoding="utf-8") as f: f.write(r.text)
                    print(f"  HTML (not JSON) saved -> {out} — inspect for correct endpoint")
        except Exception as e:
            print(f"  Error: {e}")
    return None


# ─────────────────────────────────────────────────────────────
# SOURCE C: etrain.info — Playwright delay table extractor
# ─────────────────────────────────────────────────────────────

def scrape_etrain_delays(train_numbers: list, max_trains: int = 8):
    print(f"\n[C] etrain.info Playwright delay scraper ({max_trains} trains)...")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  Playwright not installed.")
        return []

    results = []
    with sync_playwright() as p:
        profile = random.choice(STEALTH_PROFILES[:3])
        browser = p.chromium.launch(headless=True, args=[
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
            "--disable-dev-shm-usage",
        ])
        context = browser.new_context(
            user_agent=profile["User-Agent"],
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            viewport={"width": 1366, "height": 768},
            extra_http_headers={"Accept-Language":"en-IN,en;q=0.9","DNT":"1"},
        )
        context.add_init_script("""
            Object.defineProperty(navigator,'webdriver',{get:()=>undefined});
            window.chrome={runtime:{}};
        """)
        page = context.new_page()

        for tn in train_numbers[:max_trains]:
            url = f"https://etrain.info/in/{tn}"
            try:
                print(f"  Loading {url} ...")
                page.goto(url, timeout=25000, wait_until="networkidle")
                page.wait_for_timeout(int(random.uniform(2000, 3500)))

                # Evaluate JS inside real browser: extract delay table rows
                result = page.evaluate("""() => {
                    let rows = [], headers = [];
                    let tables = document.querySelectorAll("table");
                    for (let tbl of tables) {
                        let ths = Array.from(tbl.querySelectorAll("th")).map(h=>h.innerText.trim());
                        let delayRelated = ths.some(h =>
                            /delay|late|arrival|departure|actual|scheduled/i.test(h));
                        if (!delayRelated) continue;
                        headers = ths;
                        let trs = tbl.querySelectorAll("tbody tr");
                        for (let tr of trs) {
                            let cells = Array.from(tr.querySelectorAll("td,th")).map(c=>c.innerText.trim());
                            if (cells.length >= 2) rows.push(cells);
                        }
                        if (rows.length) break;
                    }
                    // Also try hydration state (window.__TRAIN_DATA__ etc)
                    let state = window.__TRAIN_DATA__ || window.__etrain || null;
                    // Try page title for train name
                    let title = document.title;
                    return {headers, rows, state, title};
                }""")

                if result.get("rows"):
                    n_rows = len(result["rows"])
                    print(f"  {tn}: {n_rows} delay rows, headers={result['headers']}")
                    results.append({
                        "train_number": tn,
                        "title":        result.get("title",""),
                        "headers":      result["headers"],
                        "delay_rows":   result["rows"][:50],  # cap at 50
                    })
                elif result.get("state"):
                    print(f"  {tn}: hydration state captured")
                    results.append({"train_number": tn, "state": result["state"]})
                else:
                    print(f"  {tn}: no delay data found (title: {result.get('title','')})")

            except Exception as e:
                print(f"  {tn}: error — {e}")

        context.close()
        browser.close()

    if results:
        out = os.path.join(RAW, "etrain_delays.json")
        with open(out,"w",encoding="utf-8") as f:
            json.dump(results, f, indent=2)
        print(f"  Saved etrain delay data -> {out}")
    return results


# ─────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print("="*60)
    print(" IRECO Stealth Scraper v2 — Pricehop techniques")
    print("="*60)

    # A. RailYatri via Playwright network interception
    df_ry = scrape_railyatri()

    # B. NTES with proper cookie harvest + injection
    ntes_data = scrape_ntes_with_cookies("12951")

    # C. etrain.info delay tables via Playwright
    top_trains = ["12951","12301","12302","12307","12003","12004","12309","12310"]
    etrain_data = scrape_etrain_delays(top_trains, max_trains=8)

    print("\n" + "="*60)
    print(" RESULTS SUMMARY")
    print("="*60)
    ry_path = os.path.join(PROC,"train_paths_railyatri.csv")
    if os.path.exists(ry_path):
        df = pd.read_csv(ry_path)
        print(f"  train_paths_railyatri.csv: {df['train_number'].nunique()} trains, {len(df)} rows")
    else:
        print("  train_paths_railyatri.csv: NOT CREATED (RailYatri blocked/changed)")

    ntes_raw = os.path.join(RAW, "ntes_live_12951.json")
    print(f"  NTES live data: {'OK' if os.path.exists(ntes_raw) else 'NOT AVAILABLE (HTML saved)'}")
    etrain_raw = os.path.join(RAW, "etrain_delays.json")
    if os.path.exists(etrain_raw):
        with open(etrain_raw) as f: ed=json.load(f)
        print(f"  etrain_delays.json: {len(ed)} trains scraped")
    else:
        print("  etrain_delays.json: NOT CREATED")
    print("="*60)
