"""Model boundary. Embeddings: local Ollama or Cloudflare. Chat: Ollama or Groq.
No tools, proxy forwarding or redirects; the Groq key is never included in errors or logs."""
import json
import logging
import math
import re
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from django.conf import settings


log = logging.getLogger(__name__)
MAX_RATE_LIMIT_WAIT = 60  # seconds; generation runs in the background worker, so one minute-window wait is fine


class AIError(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def request(path, payload, timeout=None):
    url = urlsplit(settings.OLLAMA_BASE_URL)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"} or url.path not in {"", "/"} or url.query or url.fragment or url.username or url.password:
        raise AIError("Configure Ollama on this machine's loopback interface.")
    req = Request(settings.OLLAMA_BASE_URL.rstrip("/") + path, data=json.dumps(payload).encode() if payload is not None else None, headers={"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=timeout or settings.AI_TIMEOUT_SECONDS) as response:
            raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise AIError("The model response was too large. Try a smaller request.")
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except HTTPError as exc:
        if exc.code == 404:
            raise AIError("The configured Ollama model is missing. Install it and retry.") from exc
        raise AIError("Ollama rejected the request. Check the model and input limits.") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise AIError("The local model timed out. Retry or use a smaller model.") from exc
    except URLError as exc:
        raise AIError("Cannot reach local Ollama. Start Ollama and retry.") from exc
    except (ValueError, TypeError, OSError) as exc:
        raise AIError("Ollama returned an unreadable response.") from exc


def cloudflare_embeddings(texts):
    account = settings.CLOUDFLARE_ACCOUNT_ID
    model = settings.CLOUDFLARE_EMBED_MODEL
    if not re.fullmatch(r"[a-fA-F0-9]{32}", account) or not settings.CLOUDFLARE_API_TOKEN:
        raise AIError("Set the Cloudflare account ID and Workers AI token in the server environment.")
    if not re.fullmatch(r"@cf/[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+", model):
        raise AIError("Configure a supported Cloudflare embedding model ID.")
    vectors = []
    for start in range(0, len(texts), 100):
        batch = texts[start:start + 100]
        req = Request(f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{model}",
                      data=json.dumps({"text": batch}).encode(), headers={
                          "Content-Type": "application/json",
                          "Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}",
                          "User-Agent": "MarketMinds/0.1"})
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=settings.AI_TIMEOUT_SECONDS) as response:
                raw = response.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise ValueError()
            data = json.loads(raw)
            result = data.get("result") if isinstance(data, dict) else None
            items = result.get("data") if isinstance(result, dict) else None
            if data.get("success") is not True or not isinstance(items, list) or len(items) != len(batch):
                raise ValueError()
            vectors.extend(items)
        except (HTTPError, URLError, OSError, ValueError, TypeError, AttributeError):
            # Do not expose provider responses, request bodies or credentials.
            raise AIError("Cloudflare embeddings failed. Check configuration, quotas and input limits, then retry.") from None
    return vectors


def embed(texts):
    if settings.EMBED_PROVIDER == "cloudflare":
        vectors = cloudflare_embeddings(texts)
    elif settings.EMBED_PROVIDER == "ollama":
        data = request("/api/embed", {"model": settings.OLLAMA_EMBED_MODEL, "input": texts, "truncate": False, "keep_alive": "10m"})
        vectors = data.get("embeddings")
    else:
        raise AIError("EMBED_PROVIDER must be ollama or cloudflare.")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise AIError("The embedding response was incomplete.")
    normalized = []
    dimension = None
    for vector in vectors:
        if not isinstance(vector, list) or not vector or len(vector) > 4096 or any(type(x) not in (float, int) or not math.isfinite(x) for x in vector):
            raise AIError("The embedding response was invalid.")
        dimension = dimension or len(vector)
        norm = math.sqrt(sum(x*x for x in vector))
        if len(vector) != dimension or not math.isfinite(norm) or norm == 0:
            raise AIError("The embedding dimensions changed. Re-index the documents.")
        normalized.append([x / norm for x in vector])
    return normalized


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"  # fixed host: the key is only ever sent here
STRICT_DROP = {"minLength", "maxLength", "minItems", "maxItems", "pattern", "minimum", "maximum", "title", "default", "description"}


def chat_model_name():
    return f"groq:{settings.GROQ_CHAT_MODEL}" if settings.AI_CHAT_PROVIDER == "groq" else settings.OLLAMA_CHAT_MODEL


def strict_schema(node):
    """Groq strict mode needs every property required and additionalProperties false, and does not
    document length/pattern keywords. Pydantic still enforces those limits after the response."""
    if isinstance(node, list):
        return [strict_schema(x) for x in node]
    if not isinstance(node, dict):
        return node
    out = {k: strict_schema(v) for k, v in node.items() if k not in STRICT_DROP}
    if isinstance(node.get("properties"), dict):
        # Field names are not keywords: a field called "title" must survive the drop above.
        out["properties"] = {name: strict_schema(v) for name, v in node["properties"].items()}
    if out.get("type") == "object" or "properties" in out:
        out["additionalProperties"] = False
        out["required"] = list(out.get("properties", {}))
    return out


def groq_chat(messages, schema, timeout=None, max_tokens=4000, label="chat"):
    if settings.AI_CHAT_PROVIDER != "groq":
        raise AIError("Groq is not the configured provider.")
    if not settings.GROQ_API_KEY:
        raise AIError("Set GROQ_API_KEY in the API and worker shells, or use AI_CHAT_PROVIDER=ollama.")
    payload = {"model": settings.GROQ_CHAT_MODEL, "messages": messages, "temperature": 0.1, "max_completion_tokens": max_tokens,
               "response_format": {"type": "json_schema", "json_schema": {"name": "marketminds_answer", "strict": True,
                                                                          "schema": strict_schema(schema)}}}
    if settings.GROQ_CHAT_MODEL.startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"
    req = Request(GROQ_URL, data=json.dumps(payload).encode(), headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {settings.GROQ_API_KEY}",
        "User-Agent": "MarketMinds/0.1"})  # Groq's Cloudflare blocks the default Python-urllib agent (403, error 1010)
    deadline = time.monotonic() + (timeout or settings.AI_TIMEOUT_SECONDS)
    for attempt in range(3):
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=max(1, deadline - time.monotonic())) as response:
                raw = response.read(1024 * 1024 + 1)
            if len(raw) > 1024 * 1024:
                raise AIError("The model response was too large. Try a smaller request.")
            data = json.loads(raw)
            break
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise AIError("Groq rejected the API key. Check GROQ_API_KEY.") from None
            if exc.code == 429:
                wait = retry_after(exc)
                # The free tier allows 8,000 tokens a minute; Groq's suggested wait is sometimes a little short.
                if attempt < 2 and wait <= MAX_RATE_LIMIT_WAIT and time.monotonic() + wait < deadline:
                    log.info("Groq %s: rate limited, waiting %.0fs and retrying", label, wait)
                    time.sleep(wait)
                    continue
                raise AIError(f"Groq rate limit reached. Try again in about {math.ceil(wait)} seconds.") from None
            if exc.code == 404:
                raise AIError("The configured Groq model is unavailable. Check GROQ_CHAT_MODEL.") from None
            if exc.code == 400:
                raise AIError("Groq could not produce an answer in the required format. Retry, or try another GROQ_CHAT_MODEL.") from None
            raise AIError("Groq is unavailable right now. Retry shortly.") from None
        except (TimeoutError, socket.timeout):
            raise AIError("Groq timed out. Retry or use a narrower goal.") from None
        except URLError:
            raise AIError("Cannot reach Groq. Check the internet connection.") from None
        except (ValueError, TypeError, OSError):
            raise AIError("Groq returned an unreadable response.") from None
    usage = (data.get("usage") if isinstance(data, dict) else None) or {}
    log.info("Groq %s: %s in, %s out (limit %s)", label, usage.get("prompt_tokens"), usage.get("completion_tokens"), max_tokens)
    try:
        choice = data["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise AIError("Groq returned no usable answer.") from None
    if choice.get("finish_reason") == "length":
        raise AIError("The model did not finish its answer. Retry with a narrower goal.")
    if not isinstance(content, str):
        raise AIError("Groq returned no usable answer.")
    return content


def retry_after(exc):
    """Seconds Groq asks us to wait; 60 (a full minute window) when it does not say."""
    try:
        return max(1.0, float(exc.headers.get("retry-after")))
    except (TypeError, ValueError, AttributeError):
        return 60.0


def chat(messages, schema, timeout=None, max_tokens=4000, label="chat"):
    if settings.AI_CHAT_PROVIDER == "groq":
        return groq_chat(messages, schema, timeout=timeout, max_tokens=max_tokens, label=label)
    if settings.AI_CHAT_PROVIDER != "ollama":
        raise AIError("AI_CHAT_PROVIDER must be ollama or groq.")
    data = request("/api/chat", {
        "model": settings.OLLAMA_CHAT_MODEL, "messages": messages, "format": schema,
        "stream": False, "think": False, "keep_alive": "10m",
        "options": {"temperature": 0.1, "num_ctx": 8192, "num_predict": 2200},
    }, timeout=timeout)
    if data.get("done") is not True or data.get("done_reason") == "length":
        raise AIError("The model did not finish its answer. Retry with a narrower goal.")
    content = data.get("message", {}).get("content")
    if not isinstance(content, str):
        raise AIError("The model returned no usable answer.")
    return content
