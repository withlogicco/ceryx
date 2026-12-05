"""Ceryx keeps Let's Encrypt state in its storage backend.

These tests store Let's Encrypt state where resty.auto-ssl keeps it and read it
back through a Ceryx with Let's Encrypt enabled, without a certificate
authority. Against a Redis that requires a password (the test stack's
redis-password profile), they also check that Let's Encrypt storage
authenticates with CERYX_REDIS_PASSWORD.
"""

import hashlib
import json
import socket
import sqlite3
import ssl
import time
import uuid

import requests
from utils import PEBBLE_BLOCKED_DOMAIN, SQLITE_TEST_DB, pem_fingerprint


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
    backend, lets_encrypt_host
):
    """resty.auto-ssl runs dehydrated through sockproc, which NGINX workers start
    with shell commands. When it reads those commands' exit codes as failures,
    it never records sockproc as started and waits 5 seconds before every
    certificate issuance and renewal. Ceryx's certificate authority refuses
    this host, so a working issuance attempt fails fast and Ceryx serves its
    fallback certificate.
    """
    test_host = f"{uuid.uuid4()}.{PEBBLE_BLOCKED_DOMAIN}"
    route = {"source": test_host, "target": "http://127.0.0.1:9"}
    response = requests.post(
        f"http://{lets_encrypt_host}:8080/api/routes", json=route, timeout=10
    )
    assert response.status_code == 201

    context = ssl.create_default_context()
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    started = time.monotonic()
    with (
        socket.create_connection((lets_encrypt_host, 443), timeout=30) as raw,
        context.wrap_socket(raw, server_hostname=test_host),
    ):
        elapsed = time.monotonic() - started

    assert elapsed < 4, f"TLS handshake took {elapsed:.1f}s"


def stored_lets_encrypt_value(backend, redis_client, key):
    """Read a value where resty.auto-ssl's storage adapter for backend keeps it."""
    if backend == "redis":
        return redis_client.get(key)

    with sqlite3.connect(SQLITE_TEST_DB) as db:
        row = db.execute(
            "SELECT value FROM resource WHERE kind = 'cert_data' AND key = ?", (key,)
        ).fetchone()
    return row and row[0]


def test_certificate_is_issued_on_first_request(
    backend, lets_encrypt_host, pebble, redis_client
):
    """Ceryx gets a certificate for a route's host from its certificate authority,
    Pebble here, during the first TLS handshake for it, and keeps it in storage.
    Pebble validates the HTTP-01 challenge through Ceryx, at its own host name.
    """
    route = {"source": lets_encrypt_host, "target": "http://127.0.0.1:9"}
    response = requests.post(
        f"http://{lets_encrypt_host}:8080/api/routes", json=route, timeout=10
    )
    assert response.status_code == 201

    context = ssl.create_default_context(cadata=pebble.root_certificate())
    with (
        socket.create_connection((lets_encrypt_host, 443), timeout=60) as raw,
        context.wrap_socket(raw, server_hostname=lets_encrypt_host) as connection,
    ):
        served = connection.getpeercert(binary_form=True)

    stored = json.loads(
        stored_lets_encrypt_value(backend, redis_client, f"{lets_encrypt_host}:latest")
    )
    end = "-----END CERTIFICATE-----"
    certificate = stored["fullchain_pem"].split(end)[0] + end
    assert pem_fingerprint(certificate) == hashlib.sha256(served).hexdigest()
