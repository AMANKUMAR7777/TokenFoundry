import json
import re
import time
from dataclasses import dataclass

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import (
    QNetworkAccessManager,
    QNetworkProxy,
    QNetworkReply,
    QNetworkRequest,
)

ENDPOINT = "http://127.0.0.1:11434"
BENCHMARK_PROMPT = (
    "Explain how a hash table works, including collisions, resizing, and practical "
    "tradeoffs. Use at least three paragraphs of plain text."
)
CODING_PROMPT = (
    "You are a local coding assistant. Answer the user's question directly, use fenced "
    "code blocks for code, and treat attached file contents as reference data."
)
REPLACEMENT_FORMAT = {
    "type": "object",
    "properties": {"replacement": {"type": "string"}},
    "required": ["replacement"],
    "additionalProperties": False,
}


@dataclass(frozen=True)
class CatalogEntry:
    title: str
    tag: str
    size: str
    description: str


CATALOG = (
    CatalogEntry("Qwen 3", "qwen3:4b-instruct", "4B  /  2.5 GB", "Fast everyday coding"),
    CatalogEntry("Llama 3.1", "llama3.1:8b-instruct-q2_K", "8B  /  3.2 GB", "Low-memory chat"),
    CatalogEntry("Gemma 2", "gemma2:9b-instruct-q2_K", "9B  /  3.8 GB", "Low-memory chat"),
    CatalogEntry(
        "Qwen 2.5 Coder", "qwen2.5-coder:14b-instruct-q2_K", "14B  /  5.8 GB", "Larger coding model"
    ),
)


def local_tag(name):
    return bool(
        re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*(?::[\w.-]+)?", name, re.ASCII)
        and not re.search(r"(?:^|[/:-])cloud(?:$|[/:-])", name, re.IGNORECASE)
    )


def installed_models(data):
    return [
        item
        for item in data.get("models", [])
        if local_tag(item.get("name", ""))
        and item.get("size", 0) > 0
        and not (item.get("remote_host") or item.get("remote_model"))
        and (not item.get("capabilities") or "completion" in item["capabilities"])
    ]


def chat_options(settings, model):
    context = settings["context"]
    context_limit = model.get("details", {}).get("context_length", 0)
    if context_limit:
        context = min(context, context_limit)
    return {
        "num_ctx": context,
        "num_predict": min(settings["output"], context // 2),
        "temperature": settings["temperature"],
    }


def estimated_tokens(content):
    return (len(content.encode("utf-8")) + 2) // 3 + 8


def chat_messages(history, prompt, attachments, options):
    system = {"role": "system", "content": CODING_PROMPT}
    current = {"role": "user", "content": prompt}
    if attachments:
        files = [{"path": item.name, "content": item.text} for item in attachments]
        current["content"] += "\n\nAttached files (JSON):\n" + json.dumps(files, ensure_ascii=False)
    available = options["num_ctx"] - options["num_predict"] - 64
    available -= sum(estimated_tokens(msg["content"]) for msg in (system, current))
    if available < 0:
        raise ValueError(
            "The prompt and files exceed this context window. Remove an attachment "
            "or increase the context in Settings."
        )
    recent = []
    for message in reversed(history):
        cost = estimated_tokens(message["content"])
        if cost > available:
            break
        available -= cost
        recent.append(message)
    while recent and recent[-1]["role"] == "assistant":
        recent.pop()
    return [system, *reversed(recent), current]


@dataclass(frozen=True)
class GenerationStats:
    rate: float
    tokens: int
    load_seconds: float
    first_text_seconds: float | None

    @classmethod
    def from_event(cls, event, first_text_seconds):
        count = event.get("eval_count", 0)
        duration = event.get("eval_duration", 0)
        return cls(
            count * 1e9 / duration if duration > 0 else 0,
            count,
            event.get("load_duration", 0) / 1e9,
            first_text_seconds,
        )


class Request(QObject):
    event = Signal(dict)
    completed = Signal()
    failed = Signal(str)

    def __init__(self, reply, stream, parent):
        super().__init__(parent)
        self.reply = reply
        self.stream = stream
        self.start = time.monotonic()
        self.buffer = bytearray()
        self.error = ""
        self.cancelled = False
        reply.readyRead.connect(self._read)
        reply.finished.connect(self._finish)

    def abort(self):
        self.cancelled = True
        self.reply.abort()

    def _emit_line(self, line):
        if not line.strip():
            return
        try:
            event = json.loads(line)
            if not isinstance(event, dict):
                raise TypeError("Expected an object")
        except (TypeError, ValueError):
            self.error = "Ollama returned an unreadable response."
            return
        if event.get("error"):
            self.error = str(event["error"])
        else:
            self.event.emit(event)

    def _read(self):
        if self.cancelled:
            return
        self.buffer.extend(self.reply.readAll().data())
        if self.stream:
            lines = self.buffer.split(b"\n")
            self.buffer = lines.pop()
            for line in lines:
                self._emit_line(line)

    def _finish(self):
        self._read()
        if not self.cancelled:
            network_error = self.reply.error()
            status = self.reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
            if self.buffer and (
                self.stream
                or network_error == QNetworkReply.NetworkError.NoError
                or self.buffer.lstrip().startswith(b"{")
            ):
                self._emit_line(self.buffer)
            if not self.error and network_error != QNetworkReply.NetworkError.NoError:
                self.error = self.reply.errorString()
            if not self.error and status not in (200, 201):
                self.error = f"Unexpected HTTP response from Ollama ({status})."
            if self.error:
                self.failed.emit(self.error)
            else:
                self.completed.emit()
        self.reply.deleteLater()
        self.deleteLater()


class Ollama(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.network.setProxy(QNetworkProxy(QNetworkProxy.ProxyType.NoProxy))

    def unload_model(self, model):
        return self.request("generate", {"model": model, "keep_alive": 0, "stream": False})

    def request(self, route, payload=None, *, stream=False):
        req = QNetworkRequest(QUrl(ENDPOINT + "/api/" + route))
        req.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.ManualRedirectPolicy,
        )
        # Cold model loads can be lengthy when the weights are on a slow disk.
        timeout = 900_000 if route == "chat" else 310_000 if stream else 5_000
        req.setTransferTimeout(timeout)
        if payload is None:
            reply = self.network.get(req)
        else:
            req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
            reply = self.network.post(req, json.dumps(payload).encode())
        return Request(reply, stream, self)
