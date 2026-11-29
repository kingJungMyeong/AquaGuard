from threading import BoundedSemaphore

import httpx

SLOT = BoundedSemaphore(1)
TIME_BUDGET = 55


class AgentError(Exception):
    pass


def status(settings):
    base = dict(enabled=settings.enabled, model=settings.model, context=settings.context)
    if not settings.enabled:
        return {**base, "connected": False, "installed": False, "state": "disabled"}
    try:
        with httpx.Client(timeout=2.0, trust_env=False) as client:
            r = client.get(settings.url + "/api/tags")
            r.raise_for_status()
            names = {item.get("name") or item.get("model") for item in r.json()["models"]}
        installed = settings.model in names
        return {**base, "connected": True, "installed": installed,
                "state": "ready" if installed else "missing-model"}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return {**base, "connected": False, "installed": False, "state": "unavailable"}
