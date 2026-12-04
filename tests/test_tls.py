import os

import pytest

from conftest import render_nginx_config

TLS_DIRECTIVES = (
    "ssl_protocols",
    "ssl_ciphers",
    "ssl_conf_command",
    "ssl_prefer_server_ciphers",
    "ssl_ecdh_curve",
    "ssl_dhparam",
)


def rendered_tls_directives(tmp_path, **settings):
    """The TLS directives of ceryx.conf, rendered with only these CERYX_TLS_* settings."""
    env = {name: value for name, value in os.environ.items()
           if not name.startswith("CERYX_TLS_")}
    render_nginx_config({**env, **settings}, str(tmp_path))
    with open(tmp_path / "nginx" / "ceryx.conf") as config:
        lines = (line.strip() for line in config)
        return [line for line in lines if line.startswith(TLS_DIRECTIVES)]


def test_unset_settings_render_nothing(tmp_path):
    assert rendered_tls_directives(tmp_path) == []


def test_empty_settings_render_nothing(tmp_path):
    assert rendered_tls_directives(
        tmp_path,
        CERYX_TLS_PROTOCOLS="",
        CERYX_TLS_CIPHERS="",
        CERYX_TLS_CIPHERSUITES="",
        CERYX_TLS_PREFER_SERVER_CIPHERS="",
        CERYX_TLS_ECDH_CURVE="",
        CERYX_TLS_DHPARAM="",
    ) == []


def test_settings_render_their_directives(tmp_path):
    assert rendered_tls_directives(
        tmp_path,
        CERYX_TLS_PROTOCOLS="TLSv1.2 TLSv1.3",
        CERYX_TLS_CIPHERS="ECDHE-RSA-AES128-GCM-SHA256:DHE-RSA-AES256-GCM-SHA384",
        CERYX_TLS_CIPHERSUITES="TLS_CHACHA20_POLY1305_SHA256:TLS_AES_128_GCM_SHA256",
        CERYX_TLS_PREFER_SERVER_CIPHERS="true",
        CERYX_TLS_ECDH_CURVE="X25519:secp384r1",
        CERYX_TLS_DHPARAM="/etc/ceryx/ssl/dhparam.pem",
    ) == [
        "ssl_protocols TLSv1.2 TLSv1.3;",
        "ssl_ciphers ECDHE-RSA-AES128-GCM-SHA256:DHE-RSA-AES256-GCM-SHA384;",
        "ssl_conf_command Ciphersuites TLS_CHACHA20_POLY1305_SHA256:TLS_AES_128_GCM_SHA256;",
        "ssl_prefer_server_ciphers on;",
        "ssl_ecdh_curve X25519:secp384r1;",
        "ssl_dhparam /etc/ceryx/ssl/dhparam.pem;",
    ]


@pytest.mark.parametrize("value, rendered", [
    ("true", "on"),
    ("TRUE", "on"),
    ("false", "off"),
    ("False", "off"),
    # Anything else goes to NGINX as is, which accepts on and off and
    # refuses to start with the rest.
    ("on", "on"),
    ("maybe", "maybe"),
])
def test_prefer_server_ciphers_renders_on_or_off(tmp_path, value, rendered):
    assert rendered_tls_directives(tmp_path, CERYX_TLS_PREFER_SERVER_CIPHERS=value) == [
        f"ssl_prefer_server_ciphers {rendered};"
    ]


def test_post_quantum_key_exchange_renders_as_is(tmp_path):
    assert rendered_tls_directives(
        tmp_path, CERYX_TLS_ECDH_CURVE="X25519MLKEM768:X25519"
    ) == ["ssl_ecdh_curve X25519MLKEM768:X25519;"]
