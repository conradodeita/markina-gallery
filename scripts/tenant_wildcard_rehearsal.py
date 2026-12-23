"""Native TLS rehearsal using exact runtime images and disposable synthetic data."""

import subprocess
import time
from pathlib import Path
from tempfile import mkdtemp

from scripts.credit_catalog_0137_contract import HEX
from scripts.owner_wallet_release_stage import StageError
from scripts.tenant_signup_0138_contract import require
from scripts.tenant_wildcard_artifact import PRODUCT

ROUTE = "openspec/changes/enable-tenant-subdomain-ingress/nginx-tenant-wildcard.conf"
CERT_DIR = "/data/pyp-wildcard-certificates/current"
NPM = "sha256:bd94715ff0d6f11047446b2c149d4adb45deaa8e18152b34befb13945b3dbd7b"
NGINX_LAB = """
user root;
error_log stderr;
pid /tmp/nginx.pid;
events {}
http {
    access_log off;
    client_body_temp_path /tmp/pyp-client;
    proxy_temp_path /tmp/pyp-proxy;
    fastcgi_temp_path /tmp/pyp-fastcgi;
    uwsgi_temp_path /tmp/pyp-uwsgi;
    scgi_temp_path /tmp/pyp-scgi;
    server {
        listen 80;
        server_name _;
        location /api/ {
            proxy_set_header Host $host;
            proxy_pass http://origin-api:8000/;
        }
        location / {
            proxy_set_header Host $host;
            proxy_pass http://tenant-web:3000;
        }
    }
    server {
        listen 443 ssl;
        server_name pickyourpic.com.br markina.pickyourpic.com.br;
        ssl_certificate /data/pyp-wildcard-certificates/current/fullchain.pem;
        ssl_certificate_key /data/pyp-wildcard-certificates/current/privkey.pem;
        location /api/ {
            proxy_set_header Host $host;
            proxy_pass http://origin-api:8000/;
        }
        location / {
            proxy_set_header Host $host;
            proxy_pass http://tenant-web:3000;
        }
    }
    include /data/pyp-wildcard-certificates/current/wildcard.conf;
}
"""


def _certs(root):
    subprocess.run(["/usr/bin/openssl", "req", "-x509", "-newkey", "ec",
                    "-pkeyopt", "ec_paramgen_curve:prime256v1", "-noenc",
                    "-days", "1", "-subj", "/CN=Pick-your-Pic synthetic TLS rehearsal",
                    "-addext", ("subjectAltName=DNS:pickyourpic.com.br,DNS:*.pickyourpic.com.br,"
                                "DNS:*.studio-a.pickyourpic.com.br"),
                    "-out", str(root / "fullchain.pem"), "-keyout", str(root / "privkey.pem")],
                   check=True, capture_output=True, timeout=12)


def _ready(run, api):
    limit = time.monotonic() + 150
    python = ("from urllib.request import urlopen; "
              "assert urlopen('http://tenant-web:3000/api/health',timeout=3).status==200; "
              "assert urlopen('http://127.0.0.1:8000/health',timeout=3).status==200")
    while time.monotonic() < limit:
        try:
            run("exec", api, "python", "-I", "-B", "-c", python, timeout=8)
            return
        except (StageError, subprocess.TimeoutExpired):
            time.sleep(2)
    require(False, "rehearsal_startup_timeout")


def rehearse(run, read, prepared, web, support, state):
    candidate = prepared["receipt"]["image"]
    suffix = candidate.removeprefix("sha256:")[:12]
    root = Path(mkdtemp(prefix="proof-" + suffix + "-", dir=state))
    network = "pyp-wildcard-" + root.name
    run("network", "create", "--internal", "--label", "io.pickyourpic.task=tenant-wildcard-proof", network)
    started = []
    try:
        (root / "scripts").mkdir()
        (root / "scripts/__init__.py").touch()
        for module in ("api", "check"):
            relative = f"scripts/tenant_wildcard_lab_{module}.py"
            (root / relative).write_bytes(read("show", support + ":" + relative))
        (root / "wildcard.conf").write_bytes(read("show", PRODUCT + ":" + ROUTE))
        (root / "nginx.conf").write_text(NGINX_LAB, encoding="ascii")
        _certs(root)
        mount = ("--mount", f"type=bind,source={root},target={CERT_DIR},readonly")
        common = ("run", "--detach", "--pull=never", "--network", network, "--pids-limit=128",
                  "--cpus=0.75", "--security-opt=no-new-privileges",
                  "--label", "io.pickyourpic.task=tenant-wildcard-proof")
        api = network + "-api"
        api_id = run(*common, "--memory=1g", "--name", api, "--network-alias", "origin-api", *mount,
            "--env", f"PYTHONPATH={CERT_DIR}:/app", "--entrypoint", "python", candidate,
            "-B", "-m", "scripts.tenant_wildcard_lab_api").decode().strip()
        require(HEX.fullmatch(api_id), "lab_api_identity_invalid")
        started.append(api_id)
        website = network + "-web"
        web_id = run(*common, "--memory=512m", "--name", website, "--network-alias", "tenant-web",
            "--env", "HOSTNAME=0.0.0.0", "--env", "PORT=3000", "--env", "API_ORIGIN=http://origin-api:8000",
            "--entrypoint", "node", web, "/app/server.js").decode().strip()
        require(HEX.fullmatch(web_id), "lab_web_identity_invalid")
        started.append(web_id)
        proxy = network + "-nginx"
        proxy_id = run(*common, "--memory=128m", "--name", proxy, "--network-alias", "markina-homolog-nginx", *mount,
            "--entrypoint", "nginx", NPM, "-e", "stderr", "-c", CERT_DIR + "/nginx.conf", "-g", "daemon off;").decode().strip()
        require(HEX.fullmatch(proxy_id), "lab_proxy_identity_invalid")
        started.append(proxy_id)
        _ready(run, api)
        run("exec", proxy, "nginx", "-e", "stderr", "-c", CERT_DIR + "/nginx.conf", "-t")
        result = run("exec", api, "python", "-B", "-m", "scripts.tenant_wildcard_lab_check", timeout=110)
        require(result.strip() == b"wildcard_exact_image_lab_passed", "rehearsal_result_invalid")
        proof = {"image": candidate, "product": PRODUCT, "admission": "verified",
                 "cross_tenant": "verified", "signup": "closed", "tls": "verified"}
        return proof, tuple(started)
    finally:
        stop_failed = False
        for container in reversed(started):
            try:
                run("stop", "--timeout", "6", container, timeout=15)
            except (StageError, subprocess.TimeoutExpired):
                stop_failed = True
        require(not stop_failed, "isolated_lab_stop_failed")
        # Retain the isolated network, stopped containers and synthetic inputs for diagnosis.
