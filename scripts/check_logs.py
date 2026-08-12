import urllib.request, json, os

print("=== 1. ENGINE STATE & METRICS ===")
try:
    with urllib.request.urlopen("http://localhost:8000/api/state") as resp:
        st = json.loads(resp.read().decode())
        print(f"Corridor Time: {st.get('clock_format')} | Is Running: {st.get('is_running')} | Speed: {st.get('simulation_speed')}x")
        m = st.get('metrics', {})
        total_trns = len(st.get('trains', []))
        print(f"Passenger Delay: {m.get('total_passenger_delay_min', 0):.1f} min | Freight Detention: {m.get('total_freight_detention_min', 0):.1f} min | Overtakes: {m.get('overtakes_executed')} | Finished Trains: {m.get('finished_trains')} / {total_trns}")
        
        trains = st.get('trains', [])
        running = [t for t in trains if t.get('status') == 'RUNNING']
        held = [t for t in trains if t.get('status', '').startswith('HELD')]
        finished = [t for t in trains if t.get('status') == 'FINISHED']
        not_started = [t for t in trains if t.get('status') == 'NOT_STARTED']
        print(f"\nTrain Status Summary -> Running: {len(running)} | Held: {len(held)} | Finished: {len(finished)} | Not Started: {len(not_started)}")

        print("\n--- Active Running Trains (Sample) ---")
        for t in running[:5]:
            print(f"  Train #{t['train_id']} ({t['name'][:22]}): dist={t['current_distance_km']}km | speed={t['current_speed_kmh']}km/h | GPS=[{t['lat']}, {t['lon']}]")

        if held:
            print("\n--- Currently Held Trains (G&SR Rule Reasons) ---")
            for t in held[:5]:
                print(f"  Train #{t['train_id']} ({t['name'][:22]}): status={t['status']} | held_reason={t['held_reason']} | Form={t.get('statutory_authority')}")
except Exception as e:
    print(f"Could not fetch engine state: {e}")

print("\n=== 2. STATION MASTER VHF RADIO COMMS LOG (LATEST 8 CALLS) ===")
try:
    path = "data/processed/simulation_comms_log.json"
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            logs = json.load(f)
            print(f"Total Station Master Radio Calls Logged: {len(logs)}")
            for entry in logs[-8:]:
                print(f"  [{entry.get('time')}] [{entry.get('sender')} -> {entry.get('recipient')}]: {entry.get('message')}")
except Exception as e:
    print(f"Could not read comms log file: {e}")
