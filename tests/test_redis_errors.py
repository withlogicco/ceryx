"""Ceryx answers 500 and logs why when it can't use Redis.

Each test restarts the tests' own Ceryx with Redis settings that fail, sends a
request through it, and reads its NGINX log. They skip on SQLite, and with the
Compose test stack, whose Ceryx the tests can't restart.
"""

import pytest
from client import CeryxTestClient


def proxy_request_with_redis_settings(backend, restart_ceryx, test_host, settings):
    if backend != "redis":
        pytest.skip("Redis only.")

    restart_ceryx(settings, healthy=False)
    return CeryxTestClient().get(f"http://{test_host}/")


def assert_logged_error(log, message):
    """message is on an error-level line, and no Lua code failed."""
    lines = [line for line in log.splitlines() if message in line]
    assert lines, f"{message!r} not in the log:\n{log[-2000:]}"
    assert all("[error]" in line for line in lines), "\n".join(lines)
    assert "runtime error" not in log


def test_unreachable_redis(backend, restart_ceryx, ceryx_error_log, test_host):
    # Nothing listens on the discard port.
    response = proxy_request_with_redis_settings(
        backend,
        restart_ceryx,
        test_host,
        {"CERYX_REDIS_HOST": "127.0.0.1", "CERYX_REDIS_PORT": "9"},
    )

    assert response.status_code == 500
    assert_logged_error(
        ceryx_error_log(), "Could not connect to Redis at 127.0.0.1:9: connection refused"
    )


def test_wrong_redis_password(backend, restart_ceryx, ceryx_error_log, test_host):
    response = proxy_request_with_redis_settings(
        backend,
        restart_ceryx,
        test_host,
        {"CERYX_REDIS_PASSWORD": "not-the-password"},
    )

    assert response.status_code == 500
    # Redis's answer depends on whether it requires a password at all.
    assert_logged_error(ceryx_error_log(), "Could not authenticate with Redis: ")
