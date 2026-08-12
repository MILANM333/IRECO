"""
server.py (v7 - Station Master Comms Log REST API & Persistence)
================================================================
"""

import os, sys, json, threading, time
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

sys.stdout.reconfigure(encoding="utf-8")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(BASE_DIR, "src"))

from simulation_engine import RailwaySimulationEngine

engine = RailwaySimulationEngine()

def simulation_loop():
    while True:
        if engine.is_running:
            engine.step()
            sleep_time = max(0.02, 1.0 / max(1.0, engine.simulation_speed))
            time.sleep(sleep_time)
        else:
            time.sleep(0.05)

sim_thread = threading.Thread(target=simulation_loop, daemon=True)
sim_thread.start()

class SimulationRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        web_dir = os.path.join(BASE_DIR, "web")
        super().__init__(*args, directory=web_dir, **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            state = engine.get_full_state()
            self.wfile.write(json.dumps(state).encode("utf-8"))

        elif parsed.path == "/api/corridor_tracks":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            tracks_file = os.path.join(BASE_DIR, "data", "processed", "corridor_tracks.json")
            if os.path.exists(tracks_file):
                with open(tracks_file, encoding="utf-8") as f:
                    self.wfile.write(f.read().encode("utf-8"))
            else:
                self.wfile.write(json.dumps({}).encode("utf-8"))

        elif parsed.path == "/api/comms_log":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            comms_file = os.path.join(BASE_DIR, "data", "processed", "simulation_comms_log.json")
            if os.path.exists(comms_file):
                with open(comms_file, encoding="utf-8") as f:
                    self.wfile.write(f.read().encode("utf-8"))
            else:
                self.wfile.write(json.dumps(engine.comms_log).encode("utf-8"))

        elif parsed.path == "/api/recommendation":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            recs = engine.get_ai_recommendations()
            self.wfile.write(json.dumps({"recommendations": recs}).encode("utf-8"))

        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        content_length = int(self.headers.get('Content-Length', 0))
        body_bytes = self.rfile.read(content_length) if content_length > 0 else b'{}'
        
        try:
            body = json.loads(body_bytes.decode('utf-8'))
        except Exception:
            body = {}

        if parsed.path == "/api/control":
            action = body.get("action")
            if action == "play":
                engine.is_running = True
            elif action == "pause":
                engine.is_running = False
            elif action == "reset":
                engine.reset_simulation()
            elif action == "jump":
                target_min = float(body.get("time_min", 350.0))
                engine.jump_to_time(target_min)
            elif action == "set_speed":
                speed = float(body.get("speed", 60.0))
                engine.simulation_speed = max(1.0, min(600.0, speed))

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "state": engine.get_full_state()}).encode("utf-8"))

        elif parsed.path == "/api/disrupt":
            event_type = body.get("event_type")
            params = body.get("params", {})
            engine.inject_disruption(event_type, params)

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "disruptions": engine.active_disruptions}).encode("utf-8"))

        elif parsed.path == "/api/evaluate_override":
            evaluation = engine.evaluate_officer_override(body)

            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "evaluation": evaluation}).encode("utf-8"))

        else:
            self.send_response(404)
            self.end_headers()


def run_server(port=8000):
    server_address = ('', port)
    httpd = HTTPServer(server_address, SimulationRequestHandler)
    print(f"🚀 Simulation Server v7 running on http://localhost:{port}")
    httpd.serve_forever()

if __name__ == "__main__":
    run_server()
