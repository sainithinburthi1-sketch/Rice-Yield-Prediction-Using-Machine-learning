"""Short-lived per-worker cache for successful public climate and soil responses."""

import asyncio
from collections import OrderedDict
from copy import deepcopy
import json
from time import monotonic
import httpx

_cache = OrderedDict()
stats = {"hits": 0, "retries": 0, "failures": 0}


async def get_data(url, params, timeout):
    key = (url, json.dumps(params, sort_keys=True))
    hit = _cache.get(key)
    if hit and hit[0] > monotonic():
        stats["hits"] += 1
        return deepcopy(hit[1])
    async with httpx.AsyncClient(timeout=timeout) as client:
        for attempt in range(2):
            try:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict) or data.get("error"):
                    raise ValueError("Invalid provider response")
                _cache[key] = (monotonic() + 900, deepcopy(data))
                if len(_cache) > 32:
                    _cache.popitem(last=False)
                return data
            except (httpx.TransportError, httpx.HTTPStatusError) as exc:
                if attempt or (
                    isinstance(exc, httpx.HTTPStatusError)
                    and exc.response.status_code < 500
                ):
                    stats["failures"] += 1
                    raise
                stats["retries"] += 1
                await asyncio.sleep(0.3)
