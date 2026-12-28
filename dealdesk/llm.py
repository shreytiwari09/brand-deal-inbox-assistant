"""The only file that talks to Gemini. It also saves and replays answers."""

import hashlib
import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

MODEL = "gemini-3.5-flash-lite"
BACKUP_MODEL = "gemini-3.1-flash-lite"  # Used only if the main model keeps failing. Google may retire it from May 2027.
USD_PER_MILLION = {  # Google's (input, output) prices, 28 Dec 2026. Thinking counts as output.
    MODEL: (0.30, 2.50),
    BACKUP_MODEL: (0.25, 1.50),
}
PYTHON_ONLY_FIELDS = {"check_this"}

Answer = TypeVar("Answer", bound=BaseModel)


class CallUsage(BaseModel):
    label: str
    model: str = MODEL
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    seconds: float


def cost_usd(usage: list[CallUsage]) -> float:
    total = 0.0
    for call in usage:
        input_price, output_price = USD_PER_MILLION[call.model]
        total += call.input_tokens * input_price + (call.output_tokens + call.thinking_tokens) * output_price
    return total / 1_000_000


class ModelError(Exception):
    """The model did not give a usable answer."""

    def __init__(self, label: str, reason: str):
        super().__init__(f"{label}: {reason}")
        self.label, self.reason = label, reason


class MissingResponse(Exception):
    """There is no saved answer for this exact request."""

    def __init__(self, label: str):
        super().__init__(f"No saved answer for {label}")
        self.label = label


class KeyRejected(Exception):
    """Gemini will not accept the API key."""


class ModelClient(Protocol):
    usage: list[CallUsage]

    def ask(self, system: str, payload: str, schema: type[Answer], label: str) -> Answer: ...


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic's schema, simplified: no references or defaults, every field required."""
    full = model.model_json_schema()
    shared = full.get("$defs", {})

    def simplify(node: Any) -> Any:
        if isinstance(node, list):
            return [simplify(item) for item in node]
        if not isinstance(node, dict):
            return node
        if "$ref" in node:
            return simplify(shared[node["$ref"].split("/")[-1]])
        if "properties" in node:
            properties = {
                name: simplify(value)
                for name, value in node["properties"].items()
                if name not in PYTHON_ONLY_FIELDS
            }
            return {"type": "object", "properties": properties, "required": list(properties)}
        return {key: simplify(value) for key, value in node.items() if key not in ("default", "title", "$defs")}

    return simplify(full)


RETRY_WAITS = (5, 20, 40)  # Seconds. Together just over a minute, so a per-minute limit can clear.
TEMPORARY_CODES = {408, 429, 500, 502, 503, 504, 529}


def _is_temporary(error: Exception) -> bool:
    code = getattr(error, "status_code", None)
    if code is not None:
        return code in TEMPORARY_CODES
    return isinstance(error, (TimeoutError, ConnectionError)) or bool(
        re.search(r"Timeout|Connection", type(error).__name__))


def _is_key_rejected(error: Exception) -> bool:
    code = getattr(error, "status_code", None)
    text = f"{error} {getattr(error, 'body', '')}"
    return code in (401, 403) or (code == 400 and bool(re.search(r"API.?key.?(not.valid|invalid|expired)", text, re.I)))


def _saved_path(folder: Path, model: str, system: str, payload: str, schema: type[BaseModel]) -> Path:
    # Any change to the request gives a new name, so an outdated answer is never reused.
    request = json.dumps([model, system, payload, strict_schema(schema)], sort_keys=True)
    return folder / f"{hashlib.sha256(request.encode()).hexdigest()[:24]}.json"


class GeminiClient:
    def __init__(
        self, model: str, save_dir: str | Path, sdk: Any,
        sleep: Callable[[float], None] = time.sleep, backup: str | None = None,
    ):
        self.model, self.save_dir, self.sdk, self.sleep, self.backup = model, Path(save_dir), sdk, sleep, backup
        self.main_failed = False
        self.key_rejected = self.key_tried = False
        self.first_call = threading.Lock()
        self.usage: list[CallUsage] = []

    def ask(self, system: str, payload: str, schema: type[Answer], label: str) -> Answer:
        path = _saved_path(self.save_dir, self.model, system, payload, schema)
        try:
            answer, usage = self._first_alone(system, payload, schema, label)
        except ModelError as error:
            # Saved too, so the demo shows the same failure.
            self._save(path, {"model": self.model, "label": label, "error": error.reason})
            raise
        self.usage.append(usage)
        self._save(path, {"model": usage.model, "usage": usage.model_dump(), "answer": answer.model_dump()})
        return answer

    def _first_alone(
        self, system: str, payload: str, schema: type[Answer], label: str
    ) -> tuple[Answer, CallUsage]:
        """The first call runs on its own, so a rejected key stops the run before any other call."""
        if not self.key_tried:
            with self.first_call:
                if not self.key_tried:
                    try:
                        return self._unless_rejected(system, payload, schema, label)
                    finally:
                        self.key_tried = True
        return self._unless_rejected(system, payload, schema, label)

    def _unless_rejected(
        self, system: str, payload: str, schema: type[Answer], label: str
    ) -> tuple[Answer, CallUsage]:
        if self.key_rejected:
            raise KeyRejected()
        try:
            return self._call(system, payload, schema, label)
        except KeyRejected:
            self.key_rejected = True
            raise

    def _send(self, model: str, system: str, payload: str, schema: type[BaseModel]) -> Any:
        return self.sdk.interactions.create(
            model=model,
            store=False,
            system_instruction=system,
            input=payload,
            generation_config={"thinking_level": "minimal", "max_output_tokens": 4096},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": strict_schema(schema),
            },
        )

    def _call(
        self, system: str, payload: str, schema: type[Answer], label: str
    ) -> tuple[Answer, CallUsage]:
        # Try the main model, waiting longer each time. Then do the same with the backup.
        models = [self.backup] if self.main_failed else [self.model, self.backup]
        plan = [(model, wait) for model in models if model for wait in (*RETRY_WAITS, 0)]
        for attempt, (model, wait) in enumerate(plan, start=1):
            started = time.perf_counter()
            try:
                response = self._send(model, system, payload, schema)
                break
            except Exception as error:
                if _is_key_rejected(error):
                    raise KeyRejected() from error
                if attempt == len(plan) or not _is_temporary(error):
                    raise ModelError(label, f"request failed ({type(error).__name__})") from error
                if wait:
                    self.sleep(wait)
                else:
                    self.main_failed = True  # Later calls in this run skip the main model.
        seconds = round(time.perf_counter() - started, 2)
        if response.status != "completed":
            raise ModelError(label, f"answer was {response.status}")
        try:
            answer = schema.model_validate_json(response.output_text)
        except ValidationError as error:
            raise ModelError(label, "answer did not fit the expected format") from error
        tokens = response.usage
        return answer, CallUsage(
            label=label,
            model=model,
            input_tokens=tokens.total_input_tokens or 0,
            output_tokens=tokens.total_output_tokens or 0,
            thinking_tokens=tokens.total_thought_tokens or 0,
            seconds=seconds,
        )

    def _save(self, path: Path, content: dict[str, Any]) -> None:
        self.save_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")


class ReplayClient:
    """Reads saved answers, so the demo needs no key and no network."""

    def __init__(self, model: str, save_dir: str | Path):
        self.model, self.save_dir = model, Path(save_dir)
        self.usage: list[CallUsage] = []

    def ask(self, system: str, payload: str, schema: type[Answer], label: str) -> Answer:
        path = _saved_path(self.save_dir, self.model, system, payload, schema)
        if not path.exists():
            raise MissingResponse(label)
        saved = json.loads(path.read_text(encoding="utf-8"))
        if "error" in saved:
            raise ModelError(label, saved["error"])
        self.usage.append(CallUsage.model_validate(saved["usage"]))
        return schema.model_validate(saved["answer"])
