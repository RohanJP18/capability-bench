"""One verified HTTPS connection per request. No proxy discovery, redirect or retry."""

import asyncio
import http.client
import json
import os
import ssl
import time

from ..design import IDS
from .adapters import Failure, Responses

MAX_BODY = 2_000_000


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate provider field")
    return obj


def exchange(method, path, body=None):
    if not (
        (method == "GET" and path in {"/v1/models/" + m for m in IDS})
        or (method == "POST" and path == "/v1/responses")
    ):
        raise Failure("unsupported")
    key = os.getenv("CAPABILITY_BENCH_OPENAI_API_KEY", "")
    if not key or not key.isascii() or not key.isprintable() or any(c.isspace() for c in key):
        raise Failure("auth")
    deadline = time.monotonic() + 115
    conn = http.client.HTTPSConnection(
        "api.openai.com", timeout=10, context=ssl.create_default_context()
    )
    phase = "connection_timeout"
    try:
        conn.connect()
        phase = "request_timeout"
        if time.monotonic() >= deadline:
            raise TimeoutError
        conn.sock.settimeout(max(0.01, deadline - time.monotonic()))
        conn.request(
            method,
            path,
            body,
            {
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json",
                "Accept-Encoding": "identity",
            },
        )
        response = conn.getresponse()
        if response.status != 200:
            return response.status, {}
        if response.length is not None and response.length > MAX_BODY:
            raise Failure(diagnostic="response_too_large")
        buf = bytearray()
        while len(buf) <= MAX_BODY:
            if time.monotonic() >= deadline:
                raise TimeoutError
            part = response.read1(min(65536, MAX_BODY + 1 - len(buf)))
            if not part:
                break
            buf.extend(part)
        if len(buf) > MAX_BODY:
            raise Failure(diagnostic="response_too_large")
        if response.length:
            raise Failure(diagnostic="connection_lost")
        if key.encode() in buf:
            raise Failure()
        data = json.loads(buf, object_pairs_hook=unique)
        if not isinstance(data, dict) or key in json.dumps(data, ensure_ascii=False):
            raise Failure(diagnostic="malformed_provider_response")
        return 200, data
    except Failure:
        raise
    except TimeoutError:
        raise Failure(diagnostic=phase) from None
    except ssl.SSLError:
        raise Failure(diagnostic="tls_failure") from None
    except (OSError, http.client.HTTPException):
        raise Failure(diagnostic="connection_lost") from None
    except (ValueError, RecursionError):
        raise Failure(diagnostic="malformed_provider_response") from None
    except Exception:
        raise Failure() from None
    finally:
        conn.close()


async def access():
    for name in IDS:
        status, data = await asyncio.wait_for(
            asyncio.to_thread(exchange, "GET", "/v1/models/" + name), 120
        )
        if status != 200 or data.get("id") != name:
            raise Failure("identity")


class AuthorizedPost:
    """A request needs an unconsumed permit issued by the shared ledger."""

    def __init__(self, campaign, pricing):
        self.campaign = campaign
        self.pricing = pricing

    async def __call__(self, url, body):
        from .campaign import authorization

        if (
            getattr(self.campaign, "scope", None) == "simulation"
            or url != Responses.endpoint
            or authorization(self.pricing) != self.campaign.auth
        ):
            raise Failure("auth")
        if not self.campaign.consume(body, self.pricing):
            raise Failure("auth")
        return await asyncio.wait_for(
            asyncio.to_thread(exchange, "POST", "/v1/responses", body), 120
        )
