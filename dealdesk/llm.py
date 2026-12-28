"""The only file that talks to Gemini. It also saves and replays answers."""

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

MODEL = "gemini-3.5-flash-lite"
USD_PER_MILLION = {"input": 0.30, "output": 2.50}  # Google's price, 28 Dec 2026. Thinking counts as output.
PYTHON_ONLY_FIELDS = {"check_this"}

Answer = TypeVar("Answer", bound=BaseModel)


class CallUsage(BaseModel):
    label: str
    input_tokens: int
    output_tokens: int
    thinking_tokens: int
    seconds: float


def cost_usd(usage: list[CallUsage]) -> float:
    return sum(
        call.input_tokens * USD_PER_MILLION["input"]
        + (call.output_tokens + call.thinking_tokens) * USD_PER_MILLION["output"]
        for call in usage
    ) / 1_000_000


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


def _saved_path(folder: Path, model: str, system: str, payload: str, schema: type[BaseModel]) -> Path:
    # Any change to the request gives a new name, so an outdated answer is never reused.
    request = json.dumps([model, system, payload, strict_schema(schema)], sort_keys=True)
    return folder / f"{hashlib.sha256(request.encode()).hexdigest()[:24]}.json"


class GeminiClient:
    def __init__(self, model: str, save_dir: str | Path, sdk: Any):
        self.model, self.save_dir, self.sdk = model, Path(save_dir), sdk
        self.usage: list[CallUsage] = []

    def ask(self, system: str, payload: str, schema: type[Answer], label: str) -> Answer:
        path = _saved_path(self.save_dir, self.model, system, payload, schema)
        try:
            answer, usage = self._call(system, payload, schema, label)
        except ModelError as error:
            # Saved too, so the demo shows the same failure.
            self._save(path, {"model": self.model, "label": label, "error": error.reason})
            raise
        self.usage.append(usage)
        self._save(path, {"model": self.model, "usage": usage.model_dump(), "answer": answer.model_dump()})
        return answer

    def _call(
        self, system: str, payload: str, schema: type[Answer], label: str
    ) -> tuple[Answer, CallUsage]:
        started = time.perf_counter()
        try:
            response = self.sdk.interactions.create(
                model=self.model,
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
        except Exception as error:  # The SDK has already retried network problems.
            raise ModelError(label, f"request failed ({type(error).__name__})") from error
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
