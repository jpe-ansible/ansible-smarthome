"""WebSocket fetch helpers for the Home Assistant SSoT job.

Connection logic isolated from the DiffSync job so the main job file stays
under the token limit. These helpers handle the Home Assistant WebSocket API
handshake and command execution.

The connection is described by a Nautobot ExternalIntegration (its ``remote_url``
is the Home Assistant base URL) whose SecretsGroup carries the long-lived access
token as a ``token`` Secret with ``HTTP`` access type; the job input is an
ObjectVar selecting that ExternalIntegration, and no URL or token appears
anywhere in this file.

Live-validation notes: the ExternalIntegration field names (``remote_url``,
``secrets_group``, ``timeout``) and the WebSocket command types
(``config/{device,entity,area}_registry/list``, ``get_states``, the ``auth``
handshake and the ``result`` envelope) are read from Home Assistant's
``websocket_api`` and ``config`` components and Nautobot 3.x;
``websocket-client`` is installed into the venv by ``nautobot_pip_packages``.
"""
from __future__ import annotations

import json
from time import monotonic

# The WebSocket API endpoint on every Home Assistant instance.
WEBSOCKET_PATH = "/api/websocket"
# The commands the job sends after auth, in order, with their payload keys.
HA_COMMANDS = (
    ("devices", "config/device_registry/list"),
    ("entities", "config/entity_registry/list"),
    ("areas", "config/area_registry/list"),
    ("states", "get_states"),
)


def _ha_websocket_url(remote_url: str) -> str:
    """Return the instance's WebSocket endpoint from its base URL.

    https speaks wss and http speaks ws, and the WebSocket API always lives
    at ``/api/websocket``. The URL comes from the ExternalIntegration — no
    instance address is written here.
    """
    base = str(remote_url).strip().rstrip("/")
    if "://" in base:
        scheme, rest = base.split("://", 1)
    else:
        scheme, rest = "https", base
    websocket_scheme = "wss" if scheme == "https" else "ws"
    return websocket_scheme + "://" + rest + WEBSOCKET_PATH


def _ha_command(connection, msg_id: int, command: str, timeout):
    """Send one command and return its result, skipping interleaved events.

    Home Assistant pushes ``event`` messages between results; only the
    envelope whose id matches the request carries the answer. Each command
    gets one absolute deadline, so a stream of unrelated events cannot keep
    this loop alive indefinitely.
    """
    connection.send(json.dumps({"id": msg_id, "type": command}))
    deadline = monotonic() + timeout
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError(
                f"Home Assistant command {command!r} did not complete within {timeout} seconds"
            )
        connection.settimeout(remaining)
        message = json.loads(connection.recv())
        if message.get("id") != msg_id or message.get("type") != "result":
            continue
        if not message.get("success"):
            raise ValueError(f"Home Assistant command {command!r} failed: {message.get('error')}")
        return message.get("result")


def fetch_ha_payloads(remote_url, token, timeout=30):
    """Connect to Home Assistant and return the registry and state payloads.

    Authenticates with the long-lived access token per the WebSocket API
    handshake (the token is never logged and never leaves this function),
    then runs the registry/state list commands. Returns a dict with
    ``devices``, ``entities``, ``areas`` and ``states`` lists.
    """
    try:
        import websocket  # the websocket-client distribution
    except ImportError as exc:
        raise ImportError(
            "websocket-client is required for the Home Assistant sync; it is "
            "installed into the Nautobot venv by nautobot_pip_packages."
        ) from exc

    connection = websocket.create_connection(
        _ha_websocket_url(remote_url),
        timeout=timeout,
    )
    try:
        hello = json.loads(connection.recv())
        if hello.get("type") != "auth_required":
            raise ValueError(
                "Home Assistant WebSocket handshake did not start: got "
                f"{hello.get('type')!r}, expected 'auth_required'"
            )
        connection.send(json.dumps({"type": "auth", "access_token": token}))
        verdict = json.loads(connection.recv())
        if verdict.get("type") != "auth_ok":
            raise ValueError(
                f"Home Assistant rejected the access token ({verdict.get('type')!r}); "
                "check the token Secret in the ExternalIntegration's SecretsGroup"
            )
        payloads = {}
        for msg_id, (key, command) in enumerate(HA_COMMANDS, start=1):
            payloads[key] = _ha_command(connection, msg_id, command, timeout) or []
        return payloads
    finally:
        connection.close()
