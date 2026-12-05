"""Ceryx keeps Let's Encrypt state in its storage backend.

These tests store Let's Encrypt state where resty.auto-ssl keeps it and read it
back through a Ceryx with Let's Encrypt enabled, without a certificate
authority. Against a Redis that requires a password (the test stack's
redis-password profile), they also check that Let's Encrypt storage
authenticates with CERYX_REDIS_PASSWORD.
"""

import socket
import sqlite3
import ssl
import time
import uuid

import requests
from utils import SQLITE_TEST_DB


def store_lets_encrypt_value(backend, redis_client, key, value):
    """Store a value where resty.auto-ssl's storage adapter for backend reads it."""
    if backend == "redis":
        redis_client.set(key, value)
        return

    with sqlite3.connect(SQLITE_TEST_DB) as db:
        db.execute(
            "INSERT INTO resource (kind, key, value) VALUES ('cert_data', ?, ?)",
            (key, value),
        )


def test_acme_challenge_is_served_from_storage(
    backend, lets_encrypt_host, redis_client, test_host
):
    token = uuid.uuid4().hex
    key_authorization = f"{token}.account-thumbprint"
    store_lets_encrypt_value(
        backend, redis_client, f"{test_host}:challenge:{token}", key_authorization
    )

    response = requests.get(
        f"http://{lets_encrypt_host}/.well-known/acme-challenge/{token}",
        headers={"Host": test_host},
        timeout=10,
    )

    assert response.status_code == 200
    assert response.text.strip() == key_authorization


def test_certificate_issuance_runs_without_waiting_for_sockproc(
    backend, lets_encrypt_host, test_host
):
    """resty.auto-ssl runs dehydrated through sockproc, which NGINX workers start
    with shell commands. When it reads those commands' exit codes as failures,
    it never records sockproc as started and waits 5 seconds before every
    certificate issuance and renewal. Ceryx's certificate authority here is
    never reached, so a working issuance attempt fails fast and Ceryx serves
    its fallback certificate.
    """
    route = {"source": test_host, "target": "http://127.0.0.1:9"}
    response = requests.post(
        f"http://{lets_encrypt_host}:8080/api/routes", json=route, timeout=10
    )
    assert response.status_code == 201

    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    started = time.monotonic()
    with socket.create_connection((lets_encrypt_host, 443), timeout=30) as raw:
        with context.wrap_socket(raw, server_hostname=test_host):
            elapsed = time.monotonic() - started

    assert elapsed < 4, f"TLS handshake took {elapsed:.1f}s"
