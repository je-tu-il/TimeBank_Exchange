# -*- coding: utf-8 -*-
"""
TimeBank Exchange - Backend Server avec Authentification & Gestion des Comptes (Payload JWT)
Port: 8087
"""
import os, sys, json, http.server, socketserver, urllib.parse, urllib.request

PORT = 8087
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

from auth_engine import AuthEngine, handle_auth_routes, get_authenticated_user

auth_engine = AuthEngine(os.path.join(BASE_DIR, "accounts.db"))

WALLET = {
    "user_id": "usr_jules",
    "balance_minutes": 45,
    "locked_status": "Actif (Restrictions appliquees)",
    "history": [
        {"timestamp": "10:15", "type": "Deblocage", "amount": 30, "reason": "Recherche partiels sur Obsidian", "approved_by": "Peer Group (3/3)"},
        {"timestamp": "13:40", "type": "Consommation", "amount": -20, "reason": "Session Instagram"},
        {"timestamp": "17:00", "type": "Transfert recu", "amount": +15, "reason": "Aide revision mathematique", "approved_by": "Alex"}
    ]
}

def handle_get(handler, parsed):
    if parsed.path == "/api/wallet":
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(json.dumps(WALLET).encode("utf-8"))
        return True

    if parsed.path == "/api/auth/me":
        ok, user_payload = get_authenticated_user(handler, auth_engine)
        if not ok:
            handler.send_response(401)
            handler.send_header("Content-Type", "application/json")
            handler.end_headers()
            handler.wfile.write(json.dumps({"success": False, "error": user_payload}).encode("utf-8"))
            return True
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(json.dumps({"success": True, "user": user_payload}).encode("utf-8"))
        return True

    return False

def handle_post(handler, parsed, payload):
    # 1. Routes Auth
    if handle_auth_routes(handler, parsed, payload, auth_engine):
        return True

    # 2. Requete de debloquage de temps d'ecran
    if parsed.path == "/api/request_time":
        raw_minutes = payload.get("minutes", 15)
        raw_reason = payload.get("reason", "")
        reason = raw_reason.strip() if isinstance(raw_reason, str) else ""
        try:
            mins = int(str(raw_minutes).strip())
        except ValueError:
            mins = 0

        error = None
        if not 5 <= mins <= 60:
            error = "Saisissez un nombre entier entre 5 et 60 minutes."
        elif len(reason) < 10:
            error = "La justification doit contenir au moins 10 caractères."
        if error:
            handler.send_response(400)
            handler.send_header("Content-Type", "application/json")
            handler.end_headers()
            handler.wfile.write(json.dumps({"error": error}).encode("utf-8"))
            return True
        WALLET["balance_minutes"] += mins
        WALLET["history"].insert(0, {"timestamp": "A l'instant", "type": "Deblocage Valide", "amount": mins, "reason": reason, "approved_by": "Validation Responsable"})
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(json.dumps({"status": "approved", "wallet": WALLET}).encode("utf-8"))
        return True

    return False

class CustomHandler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "healthy", "service": "TimeBank_Exchange", "port": PORT, "auth": "enabled"}).encode("utf-8"))
            return
        if handle_get(self, parsed):
            return
        return super().do_GET()

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        content_len = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else "{}"
        try:
            payload = json.loads(body)
        except Exception:
            payload = {}
        if handle_post(self, parsed, payload):
            return
        self.send_response(404)
        self.end_headers()

if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    os.chdir(BASE_DIR)
    with socketserver.TCPServer(("", PORT), CustomHandler) as httpd:
        print(f"[TimeBank Exchange] Serveur actif avec Auth sur http://localhost:{PORT}")
        httpd.serve_forever()
