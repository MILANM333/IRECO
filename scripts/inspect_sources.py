import sys, re, requests
sys.stdout.reconfigure(encoding="utf-8")

H = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36", "Accept-Language":"en-IN,en;q=0.9"}

# 1. Fetch NTES mntes.js to find internal API endpoint
print("=== NTES mntes.js AJAX ENDPOINTS ===")
try:
    r = requests.get("https://enquiry.indianrail.gov.in/mntes/javascripts/mntes.js?v=8", headers=H, timeout=15)
    js = r.text
    # Find all $.ajax / $.get / $.post / fetch calls with URLs
    ajax_urls = re.findall(r'(?:url\s*:|ajax\s*\(|get\s*\(|post\s*\()["\']([^"\']{3,100})["\']', js)
    print("Ajax URLs found in mntes.js:")
    for u in ajax_urls[:30]:
        print(f"  {u}")
    # Also look for action= patterns
    actions = re.findall(r'action\s*[=:]\s*["\']([^"\']+)["\']', js)
    print("Action params:", actions[:15])
    # Save for inspection
    with open("data/raw/mntes.js", "w", encoding="utf-8") as f:
        f.write(js)
    print(f"Saved mntes.js ({len(js)} chars)")
except Exception as e:
    print(f"Error: {e}")

# 2. Try the correct RailYatri booking URL with Playwright-style intercept via requests
print()
print("=== RAILYATRI CORRECT URL TEST ===")
session = requests.Session()
# Warm up first
session.get("https://www.railyatri.in/", headers=H, timeout=15)

# Try the correct booking endpoint discovered from HTML
test_urls = [
    "https://www.railyatri.in/booking/trains-between-stations?device_type_id=6&from_code=ndls&from_name=new-delhi&to_code=cnb&to_name=kanpur-central",
    "https://www.railyatri.in/trains-between-stations?from_station=NDLS&to_station=CNB&device_type_id=6",
    "https://www.railyatri.in/trains-between-stations?from_station=ndls&to_station=cnb",
]
for url in test_urls:
    try:
        r = session.get(url, headers={**H, "Referer":"https://www.railyatri.in/"}, timeout=20, allow_redirects=True)
        m = re.search(r"<title>(.*?)</title>", r.text, re.I)
        title = m.group(1).strip() if m else "no-title"
        ct = r.headers.get("Content-Type","?")
        print(f"  {r.status_code} | CT={ct[:30]} | title={title[:50]}")
        print(f"  Final URL: {r.url[:80]}")
        # Check for JSON/train data
        if "json" in ct:
            print(f"  JSON keys: {list(r.json().keys())[:8]}")
        elif "train" in r.text.lower()[:2000]:
            # Check for hydration state
            for pat in [r"window\.__PRELOADED_STATE__\s*=\s*(\{)", r"window\.__data\s*=\s*(\{)", r'"train_list"']:
                if re.search(pat, r.text[:5000]):
                    print(f"  Contains hydration pattern: {pat}")
        print()
    except Exception as e:
        print(f"  ERR: {e}")
