import urllib.request, json, time

req = urllib.request.Request("http://localhost:8000/api/control", 
                             data=json.dumps({"action": "play"}).encode(),
                             headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req) as resp:
    res = json.loads(resp.read().decode())
    print("Play action OK. Clock:", res.get("state", {}).get("clock_format"))

req_dis = urllib.request.Request("http://localhost:8000/api/disrupt",
                                 data=json.dumps({"event_type": "signal_failure", "params": {"station": "TDL", "duration": 45}}).encode(),
                                 headers={"Content-Type": "application/json"})
with urllib.request.urlopen(req_dis) as resp:
    print("Injected signal failure.")

time.sleep(2)
with urllib.request.urlopen("http://localhost:8000/api/comms_log") as resp:
    comms = json.loads(resp.read().decode())
    print(f"Comms Log Entries count: {len(comms)}")
    for entry in comms[-5:]:
        print(f"  [{entry.get('time')}] {entry.get('sender')} -> {entry.get('recipient')}: {entry.get('message')}")
