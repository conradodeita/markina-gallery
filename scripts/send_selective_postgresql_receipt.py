"""Send only the selective run receipt to the fixed OIDC-protected endpoint."""

import json
import os
import sys
import urllib.request
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

CALLBACK = "https://markina.pickyourpic.com.br/api/admin/platform/console/tenant-postgresql-recovery/receipt"
AUDIENCE = "pick-your-pic:tenant-postgresql-recovery"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def main():
    try:
        if (
            os.environ.get("SELECTIVE_EXECUTION_OUTCOME", "success") != "success"
            or os.environ.get("SELECTIVE_CLEANUP_OUTCOME", "success") != "success"
        ):
            receipt = b'{"outcome":"unknown"}'
        else:
            with (Path(os.environ["RUNNER_TEMP"]) / "pyp-selective-receipt.json").open(
                "rb"
            ) as source:
                receipt = source.read(32769)
            if len(receipt) > 32768 or not isinstance(json.loads(receipt), dict):
                receipt = b'{"outcome":"unknown"}'
        parsed = urlsplit(os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"])
        # GitHub runner selects the issuer's token request host. Restrict transport
        # to HTTPS without userinfo and never follow a redirect with credentials.
        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or not parsed.hostname
        ):
            raise ValueError
        query = [(k, v) for k, v in parse_qsl(parsed.query) if k != "audience"]
        query.append(("audience", AUDIENCE))
        token_url = urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path, urlencode(query), "")
        )
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect
        )
        request = urllib.request.Request(
            token_url,
            headers={
                "Authorization": "bearer "
                + os.environ["ACTIONS_ID_TOKEN_REQUEST_TOKEN"],
            },
        )
        with opener.open(request, timeout=20) as response:
            payload = response.read(32769)
        token = json.loads(payload)["value"]
        if not isinstance(token, str) or not 0 < len(token.encode()) <= 8192:
            raise ValueError
        request = urllib.request.Request(
            CALLBACK,
            data=receipt,
            method="POST",
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
            },
        )
        with opener.open(request, timeout=20) as response:
            if response.status != 202:
                raise ValueError
        return 0
    except Exception:  # noqa: BLE001 -- never leak callback tokens or HTTP response content.
        print("selective_receipt_delivery_unconfirmed", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
