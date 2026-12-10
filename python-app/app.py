"""Kubernetes homework - Python backend and load generator.

One image, two operating modes, selected by the APP_MODE environment variable:
  server          - Flask HTTP API (served by gunicorn on port 5000)
  load-generator  - periodically sends CPU-heavy requests to the backend Service
"""
import concurrent.futures
import os
import socket
import sys
import time

from flask import Flask, jsonify, request

VERSION = "1.0"
MESSAGE = "Hello from Python!"
MAX_COMPUTE_SECONDS = 15.0
DEFAULT_COMPUTE_SECONDS = 5.0

app = Flask(__name__)


def hostname():
    # In Kubernetes the container hostname is the Pod name.
    return socket.gethostname()


@app.get("/api/message")
def message():
    return jsonify(message=MESSAGE, application="Kubernetes homework")


@app.get("/api/info")
def info():
    return jsonify(hostname=hostname(), version=VERSION)


@app.get("/api/compute")
def compute():
    try:
        seconds = float(request.args.get("seconds", DEFAULT_COMPUTE_SECONDS))
    except ValueError:
        return jsonify(error="seconds must be a number"), 400
    seconds = max(0.0, min(seconds, MAX_COMPUTE_SECONDS))

    # CPU-intensive work: count prime numbers by trial division until the time is up.
    start = time.monotonic()
    deadline = start + seconds
    candidate, primes = 1, 0
    while time.monotonic() < deadline:
        for _ in range(200):
            candidate += 1
            if candidate < 4:
                primes += 1
                continue
            if candidate % 2 == 0:
                continue
            limit = int(candidate ** 0.5)
            d = 3
            while d <= limit and candidate % d:
                d += 2
            if d > limit:
                primes += 1
    elapsed = time.monotonic() - start
    return jsonify(
        hostname=hostname(),
        execution_time=round(elapsed, 2),
        calculation="prime numbers",
        result=primes,
    )


@app.get("/health")
def health():
    return jsonify(status="ok"), 200


# ---------------------------------------------------------------- load generator

def required_env(name):
    value = os.environ.get(name)
    if value is None or value == "":
        print(f"[load-generator] missing environment variable: {name}", flush=True)
        sys.exit(1)
    return value


def run_load_generator():
    import requests

    backend_url = required_env("BACKEND_URL").rstrip("/")
    interval = float(required_env("REQUEST_INTERVAL"))
    duration = float(required_env("COMPUTE_DURATION"))
    concurrency = int(required_env("CONCURRENT_REQUESTS"))
    url = f"{backend_url}/api/compute?seconds={duration:g}"
    print(
        f"[load-generator] BACKEND_URL={backend_url} REQUEST_INTERVAL={interval:g} "
        f"COMPUTE_DURATION={duration:g} CONCURRENT_REQUESTS={concurrency}",
        flush=True,
    )

    def call(_):
        # A new connection per request, so the Service spreads requests over the replicas.
        resp = requests.get(url, timeout=duration + 30)
        resp.raise_for_status()
        return resp.json()

    batch = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        while True:
            batch += 1
            started = time.monotonic()
            futures = [pool.submit(call, i) for i in range(concurrency)]
            ok, hosts, errors = 0, {}, []
            for f in concurrent.futures.as_completed(futures):
                try:
                    data = f.result()
                    ok += 1
                    hosts[data["hostname"]] = hosts.get(data["hostname"], 0) + 1
                except Exception as exc:  # connection errors, timeouts, HTTP errors
                    errors.append(type(exc).__name__ + ": " + str(exc)[:120])
            took = time.monotonic() - started
            print(
                f"[load-generator] batch={batch} ok={ok}/{concurrency} took={took:.1f}s hosts={hosts}",
                flush=True,
            )
            for e in errors:
                print(f"[load-generator] batch={batch} error: {e}", flush=True)
            time.sleep(interval)


def main():
    mode = os.environ.get("APP_MODE", "server")
    if mode == "server":
        os.execvp(
            "gunicorn",
            ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "16",
             "--timeout", "60", "--access-logfile", "-", "app:app"],
        )
    elif mode == "load-generator":
        run_load_generator()
    else:
        print(f"unknown APP_MODE: {mode} (expected: server or load-generator)", flush=True)
        sys.exit(2)


if __name__ == "__main__":
    main()
