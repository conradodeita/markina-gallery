"""Validate the protected signup configuration request and invoke the Oracle executor."""

import json
import os
import sys

from scripts.selective_api_stage_host import Approval
from scripts.selective_api_stage_models import require
from scripts.signup_operational_cutover import SignupCutoverError
from scripts.signup_operational_oracle import apply_on_oracle


class SignupApproval(Approval):
    workflow = ".github/workflows/signup-operational-apply.yml"
    operation = "apply"

    def run_title(self):
        return f"Signup operational apply {self.selection['fingerprint']}"


def main(support, *, retention_source):
    try:
        os.umask(0o077)
        line = sys.stdin.buffer.readline(16385)
        require(line.endswith(b"\n") and len(line) <= 16384 and not sys.stdin.buffer.read(1),
                "signup_request_invalid")
        request = json.loads(line)
        require(isinstance(request, dict), "signup_request_invalid")
        token = request.pop("npm_token", None)
        require(isinstance(token, str) and 1 <= len(token) <= 4096
                and not any(char.isspace() for char in token), "signup_npm_token_invalid")
        approval = SignupApproval(request, support)
        approval.validate()
        apply_on_oracle(approval, request["fingerprint"], npm_token=token, retention_source=retention_source)
        print('{"status":"signup_operational_verified_closed"}')
        return 0
    except SignupCutoverError as error:
        print(json.dumps({"status": "refused", "error": str(error)}))
    except Exception:  # noqa: BLE001 - redact host details and credentials.
        print('{"status":"refused","error":"signup_operational_apply_failed"}')
    return 1
