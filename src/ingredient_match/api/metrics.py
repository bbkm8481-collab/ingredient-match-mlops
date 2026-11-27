import logging
from time import perf_counter

from prometheus_client import CollectorRegistry, Counter, Histogram
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOGGER = logging.getLogger(__name__)
ROUTES = frozenset({"/similar", "/health", "/metrics", "/docs", "/openapi.json"})


class RequestMetrics:
    def __init__(self, app: ASGIApp, registry: CollectorRegistry) -> None:
        self.app = app
        self.requests = Counter(
            "ingredient_http_requests_total", "HTTP requests", ["route", "status"], registry=registry
        )
        self.latency = Histogram(
            "ingredient_http_request_duration_seconds",
            "End-to-end application response duration",
            ["route"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
            registry=registry,
        )
        self.errors = Counter(
            "ingredient_http_errors_total", "HTTP errors", ["route", "kind"], registry=registry
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        route = scope["path"] if scope["path"] in ROUTES else "other"
        status = 500
        started = perf_counter()

        async def tracked_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        try:
            await self.app(scope, receive, tracked_send)
        except Exception:
            LOGGER.exception("Unhandled request failure on route=%s", route)
            raise
        finally:
            self.requests.labels(route, str(status)).inc()
            self.latency.labels(route).observe(perf_counter() - started)
            if status >= 400:
                self.errors.labels(route, "server" if status >= 500 else "client").inc()
