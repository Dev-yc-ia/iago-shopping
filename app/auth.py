import base64
import hashlib
import json
import logging
import os
import secrets
import time
from threading import Lock
from uuid import UUID

import httpx
from cryptography.fernet import Fernet, InvalidToken

from .config import origin, project_ref


class AuthUnavailable(Exception):
    pass


def supabase(method, path, data, *, params=None, access_token=None):
    ref = project_ref()
    key = os.getenv("THIAGO_SUPABASE_PUBLISHABLE_KEY")
    if not ref or not key or not key.startswith("sb_publishable_"):
        raise AuthUnavailable
    headers = {"apikey": key}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    try:
        response = httpx.request(
            method, f"https://{ref}.supabase.co/auth/v1/{path}",
            json=data, params=params, headers=headers, timeout=8,
        )
    except httpx.RequestError:
        raise AuthUnavailable from None
    if response.status_code >= 500:
        raise AuthUnavailable
    if not response.is_success:
        return None
    try:
        return response.json() if response.content else {}
    except ValueError:
        raise AuthUnavailable from None


def identity(result):
    try:
        return str(UUID(result["user"]["id"])), min(3600, int(result["expires_in"]))
    except (KeyError, TypeError, ValueError):
        return None, 0


def password_login(email, password):
    return supabase("POST", "token", {"email": email, "password": password},
                    params={"grant_type": "password"})


def recovery_start(email, verifier):
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    supabase("POST", "recover", {"email": email, "code_challenge": challenge,
                                "code_challenge_method": "s256"},
             params={"redirect_to": origin() + "/login/retorno"})


def send_recovery(email, verifier):
    try:
        recovery_start(email, verifier)
    except AuthUnavailable:
        # The response must be identical for addresses outside the allowlist.
        logging.getLogger(__name__).warning("Falha no serviço de recuperação do Supabase.")


def recovery_exchange(code, verifier):
    return supabase("POST", "token", {"auth_code": code, "code_verifier": verifier},
                    params={"grant_type": "pkce"})


def recovery_finish(access_token, password):
    return supabase("PUT", "user", {"password": password}, access_token=access_token)


def recovery_cipher():
    try:
        return Fernet(os.environ["THIAGO_RECOVERY_KEY"].encode())
    except (KeyError, ValueError):
        raise AuthUnavailable from None


def seal_recovery(uid, access_token):
    return recovery_cipher().encrypt(json.dumps([uid, access_token]).encode()).decode()


def open_recovery(cookie):
    try:
        return json.loads(recovery_cipher().decrypt(cookie.encode(), ttl=300))
    except InvalidToken:
        return None


def new_token():
    return secrets.token_urlsafe(32)


class AttemptLimit:
    """Fixed window, bounded memory, shared by routes within one worker."""

    def __init__(self, per_key=10):
        self.lock = Lock()
        self.window = 0
        self.counts = {}
        self.total = 0
        self.per_key = per_key

    def allow(self, action, ip, email=""):
        with self.lock:
            window = int(time.monotonic() // 300)
            if window != self.window:
                self.window = window
                self.counts.clear()
                self.total = 0
            keys = [(action, "ip", ip)]
            if email:
                keys.append((action, "email", email.casefold()))
            if self.total >= 500 or any(self.counts.get(key, 0) >= self.per_key for key in keys):
                return False
            self.total += 1
            for key in keys:
                self.counts[key] = self.counts.get(key, 0) + 1
            return True
