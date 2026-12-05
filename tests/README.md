# Ceryx tests

This directory is the Ceryx test suite. The tests start Ceryx themselves, with the entrypoint (`bin/docker-entrypoint.sh`), templates and Lua code of the checkout they live in, and restart it when a test needs other settings.

The test image is the `test` target of the `Dockerfile`: the Ceryx runtime image plus the Python test environment.

## Running

- Dev container: the VS Code Testing view (SQLite), or `pytest` and `CERYX_STORAGE_BACKEND=redis pytest` in a terminal. The tests start NGINX with the checkout they live in, so they also work from a local clone.
- Docker: `docker compose -f compose.test.yml run --rm test` builds the test image, starts Pebble and runs the suite on SQLite in the `test` service (`test-sqlite` is the same). `... run --rm test-redis` runs it on Redis, and `CERYX_REDIS_PASSWORD=ceryx docker compose ... run --rm test-redis` on a Redis that requires that password. The test stack has its own project (`ceryx-test`) and network, and publishes no ports, so it never touches a local stack. Append a pytest command to narrow a run (`... run --rm test pytest tests/test_api_routes.py`), and run `docker compose -f compose.test.yml down -v` before switching setups. `export COMPOSE_FILE=compose.test.yml` shortens it to `docker compose run --rm test`.

Only one test session can run per container at a time: the tests bind ports 80, 443 and 8080 and stop every `nginx` process when they start Ceryx.

## Backend targeting

One pytest process targets one storage backend, selected by `CERYX_STORAGE_BACKEND`. Every run collects the same test node IDs, so CI reports one row per test across the backend columns.

- `redis`: all default tests run.
- `sqlite`: Redis-only assertions skip at runtime inside the test body.

Do not add parallel `Test*Redis` and `Test*SQLite` classes or select by backend marker. Add one test and let the matrix run it once per backend.

The tests that need Let's Encrypt restart their Ceryx with it enabled. In the Compose test stack, they issue certificates from Pebble, Let's Encrypt's test certificate authority, for `pebble`: the test container shares Pebble's network stack, so Pebble validates the HTTP-01 challenge at its own name through the tests' Ceryx. Pebble refuses certificates for subdomains of `blocked.ceryx.test`, for tests that need issuance to fail. `tests/pebble/` holds the configuration of Pebble and of Ceryx's dehydrated on it, which skips TLS verification: a test root no trust store has signs Pebble's own HTTPS certificate.

The `[tool.pytest]` table in `pyproject.toml` excludes `lets_encrypt` by default because ACME tests need public DNS and external network access. Run them against Let's Encrypt staging, with a domain that resolves publicly to this Ceryx on ports 80 and 443:

```bash
CERYX_LE_STAGING_DOMAIN=example.com pytest -m lets_encrypt
```

## Lua globals

No Lua module may write to `_G`: request code that does gets a "writing a global Lua variable" warning from NGINX and races with other requests. CI checks this with [luacheck](https://github.com/lunarmodules/luacheck) over `src/nginx/lualib`, using `.luacheckrc`. Run it with:

```sh
docker compose -f compose.test.yml run --rm test luacheck src/nginx/lualib
```

luacheck only sees `src/nginx/lualib`, so keep Lua code there rather than inline in the NGINX templates. Load a library that sets globals itself (like `lsqlite3`) in `init_by_lua_block` in `src/templates/nginx/nginx.conf`, where NGINX allows global writes.

## API contract

`test_openapi.py` checks the API against `docs/openapi.yaml`, read from `CERYX_TEST_OPENAPI_SPEC` (default: `docs/openapi.yaml` in the checkout under test). When you change the API, change the spec too; the contract tests fail on undocumented statuses, methods or response bodies, and on documented responses no scenario produces.

## Targeting variables

| Variable | Purpose |
|---|---|
| `CERYX_STORAGE_BACKEND` | Backend for this pytest process |
| `CERYX_HOST` | Host for proxy and TLS requests |
| `CERYX_TEST_API_URL` | API origin |
| `CERYX_REDIS_HOST` | Redis host for direct Redis assertions |
| `CERYX_REDIS_PASSWORD` | Password of that Redis, if it requires one (Compose: the value given to the test stack) |
| `CERYX_TEST_SQLITE_PATH` | SQLite database the tests start Ceryx with and assert on (default: `/var/lib/ceryx/test.db`, separate from the app's `CERYX_SQLITE_PATH`) |
| `CERYX_TEST_LETS_ENCRYPT_CA` | Certificate authority of the tests that enable Let's Encrypt (Compose: Pebble, `https://pebble:14000/dir`). Without it, one they never reach. |
| `CERYX_TEST_LETS_ENCRYPT_HOST` | Host at which that certificate authority reaches the tests' Ceryx (Compose: `pebble`, whose network stack the test container shares). Default: `CERYX_HOST`. |
| `CERYX_TEST_PEBBLE_URL` | The management API of [Pebble](https://github.com/letsencrypt/pebble), for the tests that issue certificates from it (Compose: `https://pebble:15000`). Without it, those tests skip. |
| `CERYX_TEST_ROOT`, `CERYX_TEST_NGINX_BIN` | Overrides for the checkout's `src/` and the NGINX binary (defaults: the checkout the tests live in, `nginx`). The entrypoint renders `src/templates` into a temporary directory, never into the checkout. |

Path variables (`CERYX_TEST_ROOT`, `CERYX_TEST_SQLITE_PATH`, `CERYX_TEST_OPENAPI_SPEC`) resolve relative values against the checkout the tests live in, and treat an empty value as unset.
