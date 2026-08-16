"""Ollama-gateway client (OpenAI-compatible /v1/chat/completions). Stdlib only."""
import json, time, urllib.request, urllib.error
from .config import load


class LLMError(RuntimeError):
    pass


def chat(messages, *, model=None, temperature=0.2, max_tokens=None, timeout=300,
         retries=2, stream_cb=None):
    """Call the gateway. Returns (content_text, usage_dict_or_None).

    Non-streaming for reliability. stream_cb (if given) is ignored in this build.
    Handles glm-style `reasoning` field (ignored; only `content` is returned).
    """
    cfg = load()
    model = model or cfg["model"]
    endpoint = cfg["endpoint"].rstrip("/") + "/chat/completions"
    body = {"model": model, "messages": messages, "stream": False, "temperature": temperature}
    if max_tokens:
        body["max_tokens"] = max_tokens
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]

    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read().decode("utf-8")
            resp = json.loads(raw)
            msg = resp["choices"][0]["message"]
            content = msg.get("content") or ""
            usage = resp.get("usage")
            return content, usage
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:300]}"
        except Exception as e:
            last = repr(e)
        if attempt < retries:
            time.sleep(1.0 * (attempt + 1))
    raise LLMError(f"LLM call failed after {retries + 1} attempts: {last}")


def ask(system, user, **kw):
    """Convenience: build messages and call chat. Returns (content, usage)."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})
    return chat(messages, **kw)


def chat_tools(messages, tools, *, model=None, temperature=0.2, timeout=300,
               retries=2, tool_choice="auto"):
    """OpenAI-compatible tool-use call. Returns (content, tool_calls, usage).

    tool_calls is a list of {id, type:'function', function:{name, arguments(json str)}}
    or None when the model finishes without calling tools.
    """
    cfg = load()
    model = model or cfg["model"]
    endpoint = cfg["endpoint"].rstrip("/") + "/chat/completions"
    body = {
        "model": model, "messages": messages, "stream": False,
        "temperature": temperature, "tools": tools, "tool_choice": tool_choice,
    }
    data = json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = "Bearer " + cfg["api_key"]

    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.loads(r.read().decode("utf-8"))
            msg = resp["choices"][0]["message"]
            content = msg.get("content") or ""
            tool_calls = msg.get("tool_calls") or None
            usage = resp.get("usage")
            return content, tool_calls, usage
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:400]}"
        except Exception as e:
            last = repr(e)
        if attempt < retries:
            time.sleep(1.0 * (attempt + 1))
    raise LLMError(f"LLM tool call failed after {retries + 1} attempts: {last}")