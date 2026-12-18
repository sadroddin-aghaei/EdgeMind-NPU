"""
EdgeMind NPU - Base AI Engine
Abstract interface for all inference backends.
"""

import re
import time
import logging
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Optional, List, Dict, Generator
from enum import Enum

logger = logging.getLogger(__name__)


class EngineError(RuntimeError):
    """Raised by engines for failures the UI should show as an error
    (instead of smuggling error text into the assistant's reply)."""


class EngineState(Enum):
    """Engine states."""
    UNLOADED = "unloaded"
    LOADING = "loading"
    READY = "ready"
    GENERATING = "generating"
    ERROR = "error"


@dataclass
class GenerationConfig:
    """Configuration for text generation."""
    temperature: float = 0.7
    top_p: float = 0.9
    top_k: int = 40
    max_tokens: int = 2048
    repeat_penalty: float = 1.1
    stream: bool = True
    stop_sequences: List[str] = field(default_factory=list)


@dataclass
class GenerationResult:
    """Result of a generation call."""
    text: str = ""
    tokens_generated: int = 0
    tokens_per_second: float = 0.0
    total_time_ms: float = 0.0
    finish_reason: str = "stop"
    backend_used: str = ""
    device_used: str = ""
    model_id: str = ""


@dataclass
class EngineStatus:
    """Current engine status."""
    state: EngineState = EngineState.UNLOADED
    model_id: str = ""
    model_name: str = ""
    backend: str = ""
    device: str = ""
    memory_used_mb: float = 0.0
    error_message: str = ""


class BaseEngine(ABC):
    """
    Abstract base class for all AI inference engines.
    
    Subclasses must implement:
    - load_model(): Load a model from file
    - generate(): Generate text given messages
    - generate_stream(): Generate text with streaming
    - unload_model(): Release model resources
    - get_status(): Get current engine status
    """

    def __init__(self):
        self._state = EngineState.UNLOADED
        self._model_id = ""
        self._model_name = ""
        self._load_time_ms = 0.0
        self._last_error = ""
        self._context_length = 4096
        # Set by stop_generation(); engines poll it while generating.
        self._stop_event = threading.Event()
        # llama.cpp / OpenVINO pipelines are not re-entrant.
        self._gen_lock = threading.Lock()

    @property
    def last_error(self) -> str:
        return self._last_error

    @property
    def context_length(self) -> int:
        return self._context_length

    def stop_generation(self):
        """Ask a running generation to stop as soon as possible."""
        self._stop_event.set()

    def count_tokens(self, text: str) -> int:
        """Token count (estimate unless the engine has a real tokenizer)."""
        return estimate_tokens(text)

    @property
    def state(self) -> EngineState:
        return self._state

    @property
    def is_ready(self) -> bool:
        return self._state == EngineState.READY

    @property
    def is_loaded(self) -> bool:
        return self._state in (EngineState.READY, EngineState.GENERATING)

    @abstractmethod
    def load_model(self, model_path: str, model_id: str = "",
                   **kwargs) -> bool:
        """
        Load a model from file.
        
        Args:
            model_path: Path to model file
            model_id: Model identifier
            **kwargs: Additional parameters (gpu_layers, threads, etc.)
            
        Returns:
            True if successful
        """
        pass

    @abstractmethod
    def generate(self, messages: List[Dict[str, str]],
                 config: Optional[GenerationConfig] = None) -> GenerationResult:
        """
        Generate a complete response (non-streaming).
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            config: Generation configuration
            
        Returns:
            GenerationResult with the complete text
        """
        pass

    @abstractmethod
    def generate_stream(self, messages: List[Dict[str, str]],
                        config: Optional[GenerationConfig] = None) -> Generator[str, None, None]:
        """
        Generate text with streaming.
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            config: Generation configuration
            
        Yields:
            Tokens as they are generated
        """
        pass

    @abstractmethod
    def unload_model(self):
        """Release model resources."""
        pass

    @abstractmethod
    def get_status(self) -> EngineStatus:
        """Get current engine status."""
        pass

    def get_memory_usage(self) -> Dict[str, float]:
        """Get memory usage in MB. Override for specific implementations."""
        return {"ram_mb": 0.0, "vram_mb": 0.0}

    def _measure_load_time(self, func, *args, **kwargs):
        """Measure execution time of a function."""
        start = time.time()
        result = func(*args, **kwargs)
        self._load_time_ms = (time.time() - start) * 1000
        return result

    def format_messages_for_model(self, messages: List[Dict[str, str]],
                                  system_prompt: str = "",
                                  memory_context: str = "") -> str:
        """
        Format messages into a prompt string for the model.
        Default implementation for chat-format models.
        """
        parts = []

        if system_prompt:
            parts.append(f"System: {system_prompt}")

        if memory_context:
            parts.append(memory_context)

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                parts.append(f"User: {content}")
            elif role == "assistant":
                parts.append(f"Assistant: {content}")
            elif role == "system":
                parts.append(f"System: {content}")

        parts.append("Assistant:")
        return "\n".join(parts)


def detect_chat_template(model_id: str = "", model_name: str = "") -> str:
    """
    Detect the chat template family from a model identifier.

    Returns one of: "chatml", "gemma", "phi3".
    """
    text = f"{model_id} {model_name}".lower()
    if "gemma" in text:
        return "gemma"
    if "phi-3" in text or "phi3" in text:
        return "phi3"
    return "chatml"


def build_chat_prompt(messages: List[Dict[str, str]],
                      template: str = "chatml") -> str:
    """Build a model-appropriate chat prompt from messages."""
    system_parts = [m.get("content", "") for m in messages
                    if m.get("role") == "system"]
    system_text = "\n\n".join(p for p in system_parts if p)
    chat = [m for m in messages if m.get("role") in ("user", "assistant")]

    if template == "gemma":
        # Gemma has no system role; fold it into the first user turn.
        parts = []
        for i, msg in enumerate(chat):
            content = msg.get("content", "")
            if msg["role"] == "user":
                if i == 0 and system_text:
                    content = f"{system_text}\n\n{content}"
                parts.append(f"<start_of_turn>user\n{content}<end_of_turn>")
            else:
                parts.append(f"<start_of_turn>model\n{content}<end_of_turn>")
        parts.append("<start_of_turn>model\n")
        return "\n".join(parts)

    if template == "phi3":
        parts = []
        if system_text:
            parts.append(f"<|system|>\n{system_text}<|end|>")
        for msg in chat:
            if msg["role"] == "user":
                parts.append(f"<|user|>\n{msg.get('content', '')}<|end|>")
            else:
                parts.append(f"<|assistant|>\n{msg.get('content', '')}<|end|>")
        parts.append("<|assistant|>\n")
        return "\n".join(parts)

    # Default: ChatML (Qwen and most instruct models)
    parts = []
    if system_text:
        parts.append(f"<|im_start|>system\n{system_text}<|im_end|>")
    for msg in chat:
        parts.append(
            f"<|im_start|>{msg['role']}\n{msg.get('content', '')}<|im_end|>"
        )
    parts.append("<|im_start|>assistant\n")
    return "\n".join(parts)


def stop_sequences_for(template: str) -> List[str]:
    """Stop sequences matching the chat template.

    Only template-specific markers are used. (The previous version also
    stopped on the literal text "User:", which cut off legitimate answers
    that merely mention it, e.g. dialogue examples or log excerpts.)
    """
    stops = ["</s>"]
    if template == "gemma":
        stops.insert(0, "<end_of_turn>")
    elif template == "phi3":
        stops[:0] = ["<|end|>", "<|endoftext|>"]
    else:
        stops[:0] = ["<|im_end|>", "<|endoftext|>"]
    return stops


_NON_LATIN = re.compile(r"[^\x00-\x7f]")


def estimate_tokens(text: str) -> int:
    """Cheap, conservative token estimate.

    Latin text is ~4 chars/token; Persian/Arabic/CJK and code are far denser
    in tokens, so non-ASCII heavy text is estimated at ~2 chars/token.
    Over-estimating is deliberate: it is safer to trim a little too much
    than to overflow the context window.
    """
    if not text:
        return 0
    non_latin = len(_NON_LATIN.findall(text))
    ratio = non_latin / max(1, len(text))
    chars_per_token = 2.0 if ratio > 0.25 else 3.4
    return int(len(text) / chars_per_token) + 4


def trim_messages(messages: List[Dict[str, str]], max_prompt_tokens: int,
                  count_tokens: Callable[[str], int] = estimate_tokens
                  ) -> List[Dict[str, str]]:
    """Fit a chat history into a token budget.

    * system messages are always kept,
    * the newest turns are kept, the oldest are dropped first,
    * if even the newest user message is too large it is truncated.

    Without this, a long chat (or one big attached file) overflows the model's
    context window and every later message fails with an error.
    """
    if max_prompt_tokens <= 0:
        return list(messages)

    def cost(m: Dict[str, str]) -> int:
        return count_tokens(m.get("content", "")) + 8   # role/template overhead

    system = [m for m in messages if m.get("role") == "system"]
    chat = [m for m in messages if m.get("role") != "system"]

    budget = max_prompt_tokens - sum(cost(m) for m in system)
    if budget < 64:                      # absurdly large system prompt
        system, budget = [], max_prompt_tokens

    kept: List[Dict[str, str]] = []
    for msg in reversed(chat):
        c = cost(msg)
        if c <= budget:
            kept.append(msg)
            budget -= c
        elif not kept:
            # Newest message alone is too long: keep its tail end.
            keep_chars = max(200, int(budget * 2.0))
            content = msg.get("content", "")
            clipped = "[…earlier part of the message was cut to fit the context window…]\n" \
                      + content[-keep_chars:]
            kept.append({**msg, "content": clipped})
            budget = 0
            break
        else:
            break

    kept.reverse()
    # A chat should start with a user turn.
    while kept and kept[0].get("role") == "assistant" and len(kept) > 1:
        kept.pop(0)
    return system + kept
