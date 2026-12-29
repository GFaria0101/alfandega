#!/usr/bin/env python3
"""End-to-end checks against a running service. Every response is validated against the contract.

  e2e.py flow                 submit, assess, decide, repeat a request, reject bad input
  e2e.py submit COUNT FILE    submit declarations and write their ids to FILE
  e2e.py wait FILE            fail unless all of them get assessed
  e2e.py version VERSION      wait until VERSION answers
  e2e.py share VERSION WEIGHT fail unless VERSION answers WEIGHT % of the requests, without errors
  e2e.py telemetry URL        fail unless metrics and logs reached the Datadog intake at URL

Environment: BASE_URL, API_KEY, and optionally CA_FILE and EXTRA_HEADER ("name: value").
"""

import json
import os
import ssl
import sys
import time
from pathlib import Path
from uuid import uuid4

import httpx
import yaml
from jsonschema import Draft202012Validator, FormatChecker

CONTRACT = yaml.safe_load((Path(__file__).parents[1] / "api" / "openapi.yaml").read_text(encoding="utf-8"))
SHOES = {"hs_code": "640399", "description": "Shoes", "quantity": 1, "unit_value_cents": 20000}


def client() -> httpx.Client:
    headers = {"X-Api-Key": os.environ["API_KEY"]}
    if extra := os.environ.get("EXTRA_HEADER"):
        name, value = extra.split(":", 1)
        headers[name.strip()] = value.strip()
    ca = os.environ.get("CA_FILE")
    context = ssl.create_default_context(cafile=ca) if ca else True
    return httpx.Client(base_url=os.environ["BASE_URL"], headers=headers, verify=context, timeout=10)


def expect(response: httpx.Response, status: int, schema: str):
    assert response.status_code == status, f"expected {status}, got {response.status_code}: {response.text}"
    body = response.json()
    wanted = {"$ref": f"#/components/schemas/{schema}", "components": CONTRACT["components"]}
    for entry in body if isinstance(body, list) else [body]:
        Draft202012Validator(wanted, format_checker=FormatChecker()).validate(entry)
    return body


def submit(http: httpx.Client, key: str | None = None, **changes):
    body = {"reference": f"E2E-{uuid4().hex[:8]}", "origin_country": "BR", "items": [SHOES]} | changes
    return http.post("/v1/declarations", json=body, headers={"Idempotency-Key": key or uuid4().hex})


def assessed(http: httpx.Client, declaration: str, timeout: float = 30):
    deadline = time.monotonic() + timeout
    while True:
        body = expect(http.get(f"/v1/declarations/{declaration}"), 200, "Declaration")
        if body["status"] != "RECEIVED":
            return body
        assert time.monotonic() < deadline, f"{declaration} was not assessed in {timeout}s"
        time.sleep(0.2)


def flow(http: httpx.Client) -> None:
    expect(http.get("/readyz"), 200, "Health")

    green = expect(submit(http), 202, "Declaration")
    result = assessed(http, green["id"])
    assert (result["status"], result["channel"], result["duty_cents"]) == ("RELEASED", "GREEN", 3400), result
    print("ok  an ordinary parcel is released, with duty")

    red = expect(submit(http, items=[SHOES | {"hs_code": "930200"}]), 202, "Declaration")
    assert assessed(http, red["id"])["status"] == "HELD"
    decision = f"/v1/declarations/{red['id']}/decision"
    seized = expect(http.post(decision, json={"decision": "SEIZE", "note": "no licence"}), 200, "Declaration")
    assert seized["status"] == "SEIZED"
    expect(http.post(decision, json={"decision": "RELEASE", "note": "changed my mind"}), 409, "Error")
    print("ok  restricted goods are held, and decided only once")

    key, reference = uuid4().hex, "E2E-same"
    first = expect(submit(http, key, reference=reference), 202, "Declaration")
    assert expect(submit(http, key, reference=reference), 202, "Declaration")["id"] == first["id"]
    expect(submit(http, key, reference="E2E-different"), 409, "Error")
    print("ok  a repeated request does not create a second declaration")

    expect(submit(http, items=[]), 422, "Error")
    expect(http.get("/v1/declarations", headers={"X-Api-Key": "wrong"}), 401, "Error")
    expect(http.get(f"/v1/declarations/{uuid4()}"), 404, "Error")
    expect(http.get("/v1/reports/daily"), 200, "DailyFigures")
    print("ok  errors and the report follow the contract")


def wait_for_version(http: httpx.Client, version: str) -> None:
    """Ten answers in a row, so that an old pod still in rotation is noticed."""
    deadline, streak, last = time.monotonic() + 240, 0, None
    while streak < 10:
        try:
            response = http.get("/healthz")
            last = response.json()["version"] if response.is_success else f"HTTP {response.status_code}"
        except httpx.HTTPError as error:
            last = repr(error)
        streak = streak + 1 if last == version else 0
        assert time.monotonic() < deadline, f"{version} is not serving, last answer: {last}"
        time.sleep(0.1 if streak else 2)
    print(f"ok  {version} is serving")


def share(http: httpx.Client, version: str, weight: int, requests: int = 300) -> None:
    """Wait for the split to start, then measure it. An error in any request fails the check."""
    deadline = time.monotonic() + 120
    while expect(http.get("/healthz"), 200, "Health")["version"] != version:
        assert time.monotonic() < deadline, f"{version} never received ordinary traffic"
        time.sleep(0.2)
    answers = [expect(http.get("/healthz"), 200, "Health")["version"] for _ in range(requests)]
    measured = 100 * answers.count(version) / requests
    # Four standard deviations: a correct split fails about once in 16,000 runs.
    margin = 400 * (weight / 100 * (1 - weight / 100) / requests) ** 0.5
    assert abs(measured - weight) <= margin, f"{version} answered {measured:.0f}%, expected {weight}%"
    print(f"ok  {requests} requests, no errors, {measured:.0f}% answered by {version} (weight {weight}%)")


def payloads(http: httpx.Client, endpoint: str) -> str:
    response = http.get("/fakeintake/payloads", params={"endpoint": endpoint, "format": "json"})
    response.raise_for_status()
    return json.dumps(response.json())


def telemetry(url: str) -> None:
    wanted = {
        "/api/v2/series": ["alfandega.http.requests", "alfandega.declarations.assessed", "alfandega.outbox.pending",
                           "alfandega.queue.depth"],
        "/api/v2/logs": ["alfandega-api", "alfandega-worker", "declaration assessed"],
    }
    deadline = time.monotonic() + 60
    with httpx.Client(base_url=url, timeout=20) as http:
        while True:
            missing = [f"{endpoint} {name}" for endpoint, names in wanted.items()
                       for text in [payloads(http, endpoint)] for name in names if name not in text]
            if not missing:
                break
            assert time.monotonic() < deadline, f"never reached the intake: {missing}"
            time.sleep(3)
    print("ok  the Datadog agent delivered metrics and logs")


def main() -> None:
    match sys.argv[1:]:
        case ["flow"]:
            with client() as http:
                flow(http)
        case ["submit", count, file]:
            with client() as http:
                ids = [expect(submit(http), 202, "Declaration")["id"] for _ in range(int(count))]
            Path(file).write_text("\n".join(ids), encoding="utf-8")
            print(f"ok  {len(ids)} declarations accepted")
        case ["wait", file]:
            ids = Path(file).read_text(encoding="utf-8").split()
            with client() as http:
                for declaration in ids:
                    assert assessed(http, declaration, timeout=60)["status"] == "RELEASED"
            print(f"ok  all {len(ids)} were assessed, none lost")
        case ["version", version]:
            with client() as http:
                wait_for_version(http, version)
        case ["share", version, weight]:
            with client() as http:
                share(http, version, int(weight))
        case ["telemetry", url]:
            telemetry(url)
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
