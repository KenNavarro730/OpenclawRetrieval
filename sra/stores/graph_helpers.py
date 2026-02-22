"""
Helper functions for interacting with Graphiti REST API.
These are NOT async — they use synchronous urllib calls because they're invoked
from CLI scripts, not from an event loop.
"""

import json
import urllib.error
import urllib.parse
import urllib.request

GRAPHITI_URL = "http://localhost:8001"


def search_facts(query: str, group_id: str = None, max_results: int = 10) -> list[dict]:
    """Search for facts/relationships in the knowledge graph."""
    payload = {"query": query, "max_facts": max_results}
    if group_id:
        payload["group_ids"] = [group_id]
    return _post(f"{GRAPHITI_URL}/search", payload)


def search_nodes(query: str, group_id: str = None, max_results: int = 10) -> list[dict]:
    """Search for entity nodes using Graphiti's unified search endpoint."""
    payload = {"query": query, "max_nodes": max_results}
    if group_id:
        payload["group_ids"] = [group_id]
    return _post(f"{GRAPHITI_URL}/search", payload)


def get_episodes(group_id: str = None, count: int = 20) -> list[dict]:
    """Get recent episodes."""
    if not group_id:
        return {"error": "Graphiti API requires group_id for /episodes/{group_id}"}
    encoded_group = urllib.parse.quote(group_id, safe="")
    return _get(f"{GRAPHITI_URL}/episodes/{encoded_group}?last_n={int(count)}")


def check_health() -> bool:
    """Check if Graphiti is running."""
    try:
        result = _get(f"{GRAPHITI_URL}/healthcheck")
        return not (isinstance(result, dict) and "error" in result)
    except Exception:
        return False


def _post(url, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return {"error": f"HTTP {e.code} at {url}: {body}"}
    except Exception as e:
        return {"error": str(e)}


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        return {"error": f"HTTP {e.code} at {url}: {body}"}
    except Exception as e:
        return {"error": str(e)}
