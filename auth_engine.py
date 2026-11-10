# -*- coding: utf-8 -*-
"""
auth_engine.py - Moteur d'Authentification & Gestion des Comptes avec Payload JWT
Module universel standard sans dependance externe (hashlib, hmac, sqlite3, base64).
Fournit : Inscription, Connexion, Hash securise PBKDF2-SHA256, Tokens JWT signes,
Verification de permissions (Free vs Pro) et deduction de credits.
"""

import os
import sys
import json
import time
import hmac
import hashlib
import base64
import sqlite3
import secrets
from contextlib import contextmanager

SECRET_KEY = os.environ.get("AUTH_SECRET_KEY", "projets-perso-jwt-secret-salt-2026-secure-key-998877")

def b64_encode(data_bytes):
    return base64.urlsafe_b64encode(data_bytes).decode('utf-8').rstrip('=')

def b64_decode(data_str):
    padding = '=' * (4 - len(data_str) % 4)
    return base64.urlsafe_b64decode(data_str + padding)

class AuthEngine:
    def __init__(self, db_path="accounts.db"):
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _db(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self):
        with self._db() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    salt TEXT NOT NULL,
                    name TEXT,
                    tier TEXT DEFAULT 'free',
                    credits INTEGER DEFAULT 20,
                    created_at REAL
                )
            """)

    @staticmethod
    def hash_password(password, salt=None):
        if not salt:
            salt = secrets.token_hex(16)
        pwd_hash = hashlib.pbkdf2_hmac(
            'sha256',
            password.encode('utf-8'),
            salt.encode('utf-8'),
            iterations=100000
        ).hex()
        return pwd_hash, salt

    def create_token(self, user_row, expires_in=86400 * 7):
        """Cree un token JWT contenant le payload utilisateur."""
        header = {"alg": "HS256", "typ": "JWT"}
        now = int(time.time())
        payload = {
            "sub": user_row["id"],
            "email": user_row["email"],
            "name": user_row["name"],
            "tier": user_row["tier"],
            "credits": user_row["credits"],
            "iat": now,
            "exp": now + expires_in
        }
        
        header_b64 = b64_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))
        payload_b64 = b64_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))
        signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
        signature = hmac.new(SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
        sig_b64 = b64_encode(signature)
        
        token = f"{header_b64}.{payload_b64}.{sig_b64}"
        return token, payload

    def verify_token(self, token):
        """Verifie la signature et l'expiration du token, retourne (is_valid, payload_or_err)."""
        if not token or not isinstance(token, str):
            return False, "Token manquant"
        
        parts = token.strip().split('.')
        if len(parts) != 3:
            return False, "Format de token invalide"
        
        header_b64, payload_b64, sig_b64 = parts
        signing_input = f"{header_b64}.{payload_b64}".encode('utf-8')
        expected_sig = hmac.new(SECRET_KEY.encode('utf-8'), signing_input, hashlib.sha256).digest()
        actual_sig = b64_decode(sig_b64)
        
        if not hmac.compare_digest(expected_sig, actual_sig):
            return False, "Signature invalide ou token altere"
        
        try:
            payload = json.loads(b64_decode(payload_b64).decode('utf-8'))
        except Exception:
            return False, "Payload decode invalide"
        
        if payload.get("exp") and time.time() > payload["exp"]:
            return False, "Token expire"
        
        return True, payload

    def register(self, email, password, name=None, tier="free", initial_credits=20):
        email = email.strip().lower()
        if not email or "@" not in email:
            return False, "Adresse email invalide"
        if len(password) < 6:
            return False, "Le mot de passe doit faire au moins 6 caracteres"
        
        name = name or email.split('@')[0].capitalize()
        pwd_hash, salt = self.hash_password(password)
        user_id = f"usr_{secrets.token_hex(8)}"
        
        try:
            with self._db() as conn:
                conn.execute(
                    "INSERT INTO users (id, email, password_hash, salt, name, tier, credits, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (user_id, email, pwd_hash, salt, name, tier, initial_credits, time.time())
                )
            
            user = self.get_user_by_id(user_id)
            token, payload = self.create_token(user)
            return True, {"token": token, "user": payload}
        except sqlite3.IntegrityError:
            return False, "Un compte avec cette adresse email existe deja"

    def login(self, email, password):
        email = email.strip().lower()
        with self._db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user:
                return False, "Identifiants invalides (utilisateur inconnu)"
            
            pwd_hash, _ = self.hash_password(password, salt=user["salt"])
            if pwd_hash != user["password_hash"]:
                return False, "Mot de passe incorrect"
            
            token, payload = self.create_token(user)
            return True, {"token": token, "user": payload}

    def get_user_by_id(self, user_id):
        with self._db() as conn:
            return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def deduct_credits(self, user_id, amount=1):
        with self._db() as conn:
            user = conn.execute("SELECT credits, tier FROM users WHERE id = ?", (user_id,)).fetchone()
            if not user:
                return False, "Utilisateur introuvable"
            if user["tier"] != "enterprise" and user["credits"] < amount:
                return False, f"Credits insuffisants ({user['credits']} restants, requis: {amount})"
            
            new_credits = user["credits"] if user["tier"] == "enterprise" else user["credits"] - amount
            conn.execute("UPDATE users SET credits = ? WHERE id = ?", (new_credits, user_id))
            return True, new_credits

    def upgrade_tier(self, user_id, new_tier="pro", bonus_credits=100):
        with self._db() as conn:
            conn.execute("UPDATE users SET tier = ?, credits = credits + ? WHERE id = ?", (new_tier, bonus_credits, user_id))
        updated = self.get_user_by_id(user_id)
        token, payload = self.create_token(updated)
        return True, {"token": token, "user": payload}


def handle_auth_routes(handler, parsed, payload_data, auth_engine):
    """
    Gestionnaire universel des routes d'authentification pour serveur HTTP standard.
    Gere /api/auth/register, /api/auth/login, /api/auth/me, /api/auth/upgrade.
    """
    path = parsed.path
    if path == "/api/auth/register":
        email = payload_data.get("email", "")
        password = payload_data.get("password", "")
        name = payload_data.get("name", "")
        ok, res = auth_engine.register(email, password, name)
        status = 200 if ok else 400
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(json.dumps({"success": ok, "data" if ok else "error": res}).encode("utf-8"))
        return True

    if path == "/api/auth/login":
        email = payload_data.get("email", "")
        password = payload_data.get("password", "")
        ok, res = auth_engine.login(email, password)
        status = 200 if ok else 401
        handler.send_response(status)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(json.dumps({"success": ok, "data" if ok else "error": res}).encode("utf-8"))
        return True

    if path == "/api/auth/upgrade":
        auth_header = handler.headers.get("Authorization", "")
        token = auth_header.replace("Bearer ", "").strip() if "Bearer " in auth_header else payload_data.get("token", "")
        ok, user_payload = auth_engine.verify_token(token)
        if not ok:
            handler.send_response(401)
            handler.send_header("Content-Type", "application/json")
            handler.end_headers()
            handler.wfile.write(json.dumps({"success": False, "error": user_payload}).encode("utf-8"))
            return True
        
        tier = payload_data.get("tier", "pro")
        ok_up, res = auth_engine.upgrade_tier(user_payload["sub"], new_tier=tier)
        handler.send_response(200 if ok_up else 400)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        handler.wfile.write(json.dumps({"success": ok_up, "data": res}).encode("utf-8"))
        return True

    return False

def get_authenticated_user(handler, auth_engine):
    """Extrait le token JWT du header Authorization Bearer et verifie l'utilisateur."""
    auth_header = handler.headers.get("Authorization", "")
    if "Bearer " not in auth_header:
        return None, "En-tete Authorization Bearer manquant"
    token = auth_header.replace("Bearer ", "").strip()
    return auth_engine.verify_token(token)
