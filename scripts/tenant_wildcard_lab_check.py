"""Check real HTTPS routing and authorization through the isolated Nginx."""

import http.client
import json
import socket
import ssl
import time

import pyotp

from scripts.tenant_wildcard_lab_api import DOMAIN, PASSWORD, TOTP

ORIGIN = "markina-homolog-nginx"
CERT = "/data/pyp-wildcard-certificates/current/fullchain.pem"


class Probe(http.client.HTTPSConnection):
    def connect(self):
        ctx = ssl.create_default_context(cafile=CERT)
        raw = socket.create_connection((ORIGIN, 443), timeout=5)
        try:
            self.sock = ctx.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


def send(host, path="/", method="GET", body=None, headers=None):
    conn = Probe(host, timeout=8)
    try:
        conn.request(method, path, None if body is None else json.dumps(body),
                     {"Content-Type": "application/json", **(headers or {})})
        response = conn.getresponse()
        return response.status, response.read(), response.getheader("set-cookie")
    finally:
        conn.close()


def expect(status, host, path="/", **fields):
    code, body, cookie = send(host, path, **fields)
    if code != status:
        raise RuntimeError(f"unexpected_status_{code}_expected_{status}")
    return body, cookie


def check():
    a, b = "studio-a." + DOMAIN, "studio-b." + DOMAIN
    markina = "markina." + DOMAIN
    for host, path in ((DOMAIN, "/photographer-signup"), (markina, "/"),
                       (a, "/admin/settings"), (b, "/")):
        page, _ = expect(200, host, path)
        if b"/_next/" not in page:
            raise RuntimeError("frontend_page_missing")
    expect(200, markina, "/api/health")
    expect(404, DOMAIN, "/api/auth/photographer-signup/config")
    expect(404, a, "/api/_tenant-ingress/check")
    for label in ("unknown", "reserved", "suspended", "deep.studio-a", "www"):
        expect(403, f"{label}.{DOMAIN}", headers={"X-Forwarded-Host": a})
    expect(421, a, headers={"Host": b})
    path = "/api/auth/admin/password"
    login = {"email": "studio-a@example.invalid", "password": PASSWORD}
    expect(401, b, path, method="POST", body=login)
    challenge, _ = expect(202, a, path, method="POST", body=login)
    totp = pyotp.TOTP(TOTP)
    challenge = {**json.loads(challenge), "code": totp.now()}
    challenge = {key: challenge[key] for key in ("challenge_id", "code")}
    path = "/api/auth/admin/totp"
    expect(401, b, path, method="POST", body=challenge)
    _, cookie = expect(200, a, path, method="POST", body=challenge)
    if not cookie or "domain=" in cookie.lower():
        raise RuntimeError("host_only_session_missing")
    session = cookie.split(";", 1)[0]
    expect(200, a, "/api/auth/identity", headers={"Cookie": session})
    expect(403, b, "/api/auth/identity", headers={"Cookie": session})
    path = "/api/admin/security/totp/recovery-codes"
    body = {"current_password": PASSWORD, "second_factor_code": totp.at(time.time() + 30)}
    expect(403, a, path, method="POST", body=body, headers={"Cookie": session, "Origin": "https://" + b})
    expect(200, a, path, method="POST", body=body, headers={"Cookie": session, "Origin": "https://" + a})


if __name__ == "__main__":
    check()
    print("wildcard_exact_image_lab_passed")
