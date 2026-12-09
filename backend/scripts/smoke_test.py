#!/usr/bin/env python3
"""End-to-end smoke test for a deployed PolicyLens AI environment.

Exercises the full signed-in production flow against a real, running API:
login (OTP) -> upload a policy -> wait for analysis -> ask a question and
confirm the answer is cited. Run this after every deploy, not just in CI
against an ephemeral test database, since it's the only thing that checks
the pieces nothing else does on their own: that OTP mail actually gets
delivered, that object storage/background ingestion work against the real
provider config, and that the LLM/embedding setup is wired up correctly.

Usage:
    python scripts/smoke_test.py --base-url https://policylens-api.onrender.com

Environment variables (all optional, see --help for the equivalent flags):
    SMOKE_TEST_BASE_URL     API base URL (default: http://localhost:8000)
    SMOKE_TEST_EMAIL        Dedicated test account email
                            (default: smoke-test@policylens.ai)
    SMOKE_TEST_OTP_CODE     OTP code to use instead of the API's debug_code.
                            Required against any environment with
                            EMAIL_PROVIDER set (i.e. production) — the OTP
                            there goes to a real inbox for the test account,
                            so fetch it from that inbox and pass it here.
    SMOKE_TEST_POLICY_FILE  Path to a policy PDF to upload
                            (default: a sample from ../test-documents)
    SMOKE_TEST_QUESTION     Question to ask the policy chat
                            (default: a generic coverage question)

Exits 0 on success, 1 on any failed step.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import requests

DEFAULT_POLICY_FILE = Path(__file__).resolve().parent.parent.parent / "test-documents" / "star_superstar.pdf"
DEFAULT_QUESTION = "Is maternity covered, and if so after what waiting period?"

# Ingestion runs OCR + LLM structuring in a background task — bounded wait,
# not indefinite, so this script fails loudly instead of hanging in CI/cron.
INGESTION_POLL_INTERVAL_SECONDS = 5
INGESTION_TIMEOUT_SECONDS = 180


class SmokeTestFailure(Exception):
    pass


def step(label: str) -> None:
    print(f"\n-> {label}")


def request_otp(base_url: str, email: str) -> str | None:
    resp = requests.post(f"{base_url}/auth/otp/request", json={"email": email}, timeout=30)
    if not resp.ok:
        raise SmokeTestFailure(f"OTP request failed: {resp.status_code} {resp.text}")
    return resp.json().get("debug_code")


def verify_otp(base_url: str, email: str, code: str) -> str:
    resp = requests.post(f"{base_url}/auth/otp/verify", json={"email": email, "code": code}, timeout=30)
    if not resp.ok:
        raise SmokeTestFailure(f"OTP verify failed: {resp.status_code} {resp.text}")
    return resp.json()["access_token"]


def upload_policy(base_url: str, token: str, policy_file: Path) -> str:
    if not policy_file.exists():
        raise SmokeTestFailure(f"Policy file not found: {policy_file}")
    with policy_file.open("rb") as f:
        resp = requests.post(
            f"{base_url}/policies",
            headers={"Authorization": f"Bearer {token}"},
            files={"file": (policy_file.name, f, "application/pdf")},
            timeout=60,
        )
    if not resp.ok:
        raise SmokeTestFailure(f"Upload failed: {resp.status_code} {resp.text}")
    return resp.json()["id"]


def wait_for_analysis(base_url: str, token: str, policy_id: str) -> None:
    deadline = time.monotonic() + INGESTION_TIMEOUT_SECONDS
    last_status = None
    while time.monotonic() < deadline:
        resp = requests.get(
            f"{base_url}/policies/{policy_id}", headers={"Authorization": f"Bearer {token}"}, timeout=30
        )
        if not resp.ok:
            raise SmokeTestFailure(f"Polling policy status failed: {resp.status_code} {resp.text}")
        last_status = resp.json()["status"]
        if last_status == "ready":
            return
        if last_status == "failed":
            raise SmokeTestFailure("Policy ingestion failed (status=failed)")
        print(f"   ...status={last_status}, waiting")
        time.sleep(INGESTION_POLL_INTERVAL_SECONDS)
    raise SmokeTestFailure(f"Policy never reached 'ready' within {INGESTION_TIMEOUT_SECONDS}s (last={last_status})")


def check_decoded(base_url: str, token: str, policy_id: str) -> None:
    resp = requests.get(
        f"{base_url}/policies/{policy_id}/decoded", headers={"Authorization": f"Bearer {token}"}, timeout=30
    )
    if not resp.ok:
        raise SmokeTestFailure(f"Fetching decoded policy failed: {resp.status_code} {resp.text}")
    body = resp.json()
    if not body.get("fields") and not body.get("coverage_items"):
        raise SmokeTestFailure("Decoded policy came back with no fields and no coverage items")


def ask_question(base_url: str, token: str, policy_id: str, question: str) -> None:
    resp = requests.post(
        f"{base_url}/policies/{policy_id}/chat/messages",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": question},
        timeout=60,
    )
    if not resp.ok:
        raise SmokeTestFailure(f"Chat question failed: {resp.status_code} {resp.text}")
    message = resp.json()
    if not message.get("content"):
        raise SmokeTestFailure("Chat answer had no content")
    if not message.get("citations"):
        raise SmokeTestFailure(
            "Chat answer had no citations — every answer is supposed to be traceable to a source clause"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default=os.environ.get("SMOKE_TEST_BASE_URL", "http://localhost:8000"))
    parser.add_argument("--email", default=os.environ.get("SMOKE_TEST_EMAIL", "smoke-test@policylens.ai"))
    parser.add_argument("--otp-code", default=os.environ.get("SMOKE_TEST_OTP_CODE"))
    parser.add_argument(
        "--policy-file", type=Path, default=Path(os.environ.get("SMOKE_TEST_POLICY_FILE", DEFAULT_POLICY_FILE))
    )
    parser.add_argument("--question", default=os.environ.get("SMOKE_TEST_QUESTION", DEFAULT_QUESTION))
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")

    try:
        step(f"Checking {base_url}/health")
        resp = requests.get(f"{base_url}/health", timeout=30)
        if not resp.ok:
            raise SmokeTestFailure(f"Health check failed: {resp.status_code} {resp.text}")
        print(f"   {resp.json()}")

        step(f"Requesting OTP for {args.email}")
        debug_code = request_otp(base_url, args.email)
        code = args.otp_code or debug_code
        if not code:
            raise SmokeTestFailure(
                "No OTP code available: this environment doesn't return debug_code (EMAIL_PROVIDER is set), "
                "so pass the code the test account actually received via --otp-code / SMOKE_TEST_OTP_CODE"
            )

        step("Verifying OTP and signing in")
        token = verify_otp(base_url, args.email, code)
        print("   signed in")

        step(f"Uploading {args.policy_file.name}")
        policy_id = upload_policy(base_url, token, args.policy_file)
        print(f"   policy_id={policy_id}")

        step("Waiting for analysis to finish")
        wait_for_analysis(base_url, token, policy_id)
        print("   status=ready")

        step("Checking decoded policy has content")
        check_decoded(base_url, token, policy_id)
        print("   fields/coverage items present")

        step(f"Asking: {args.question!r}")
        ask_question(base_url, token, policy_id, args.question)
        print("   got a cited answer")

    except SmokeTestFailure as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        return 1
    except requests.RequestException as exc:
        print(f"\nFAILED: request error: {exc}", file=sys.stderr)
        return 1

    print("\nAll checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
