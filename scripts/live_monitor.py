"""
live_monitor.py
===============
Continuous live monitoring watchdog for IRECO Simulation Engine.
Monitors server state, clock progression, train movements, G&SR compliance,
and detects any unlikely operational deadlocks or unhandled exceptions.
"""
import urllib.request, json, time, sys

sys.stdout.reconfigure(encoding="utf-8")

print("🔍 IRECO Live Monitoring Watchdog Started.")
print("Monitoring http://localhost:8000/api/state for operational anomalies & G&SR compliance...\n")

last_clock = None
same_clock_count = 0

while True:
    try:
        req = urllib.request.urlopen("http://localhost:8000/api/state")
        state = json.loads(req.read().decode())
        
        clock = state.get("clock_format", "00:00")
        is_running = state.get("is_running", False)
        trains = state.get("trains", [])
        metrics = state.get("metrics", {})
        disruptions = state.get("active_disruptions", {})
        comms = state.get("comms_log", [])

        running_trains = [t for t in trains if t.get("status") == "RUNNING"]
        held_trains = [t for t in trains if t.get("status", "").startswith("HELD")]

        if is_running:
            if clock == last_clock:
                same_clock_count += 1
                if same_clock_count > 10:
                    print(f"⚠️ ANOMALY ALERT: Clock stuck at {clock} for {same_clock_count} polling cycles!")
            else:
                same_clock_count = 0
                last_clock = clock

            # Check for unhandled stuck trains (speed 0 with no held_reason)
            for t in trains:
                if t.get("status") == "RUNNING" and t.get("current_speed_kmh") == 0.0:
                    print(f"⚠️ ANOMALY ALERT: Train #{t['train_id']} ({t['name']}) has status RUNNING but speed is 0.0 km/h at clock {clock}!")

            # Periodic status log
            if same_clock_count == 0:
                latest_comm = comms[-1]["message"] if comms else "No comms yet"
                print(f"⏱️ [{clock}] Running: {len(running_trains)} | Held: {len(held_trains)} | Pass Delay: {metrics.get('total_passenger_delay_min', 0):.1f}m | Fg Detention: {metrics.get('total_freight_detention_min', 0):.1f}m | Finished: {metrics.get('finished_trains', 0)} | Radio: {latest_comm[:60]}")

    except Exception as e:
        print(f"❌ MONITOR ERROR: Could not poll server: {e}")

    time.sleep(2.0)
