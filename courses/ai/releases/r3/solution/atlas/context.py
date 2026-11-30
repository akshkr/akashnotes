# atlas/context.py (Day 49, adapted to LangChain messages): count, budget, cut, clear.
# Install: uv add tiktoken langchain-core · No key.
import sys
from dataclasses import dataclass

import tiktoken
from langchain_core.messages import AnyMessage, ToolMessage

try:  # the first use downloads a 3.6 MB encoding file and caches it; offline with no cache, estimate
    _ENC = tiktoken.get_encoding("o200k_base")  # approximate for GPT-6; exact counts: Day 4
except Exception as exc:
    print(f"context: no tiktoken encoding ({type(exc).__name__}); estimating 4 characters per token",
          file=sys.stderr)
    _ENC = None
CLEARED = "[cleared: {name} result, ~{n:,} tokens; call {name} again to re-read]"


def _encode(text: str) -> list:  # token ids, or 4-character pieces when the encoding isn't available
    if _ENC is None:
        return [text[i:i + 4] for i in range(0, len(text), 4)]
    return _ENC.encode(text, disallowed_special=())


def _decode(ids: list) -> str:
    return "".join(ids) if _ENC is None else _ENC.decode(ids)


def count_tokens(text: str) -> int:
    return len(_encode(text))


def truncate_middle(text: str, max_tokens: int) -> str:
    """Keep the head (the question) and the tail (the last error); cut the middle of long logs."""
    ids = _encode(text)
    if len(ids) <= max_tokens:
        return text
    half = max_tokens // 2
    return (_decode(ids[:half]) + f"\n[... {len(ids) - max_tokens:,} tokens cut by Atlas ...]\n"
            + _decode(ids[-half:]))


@dataclass(frozen=True)
class ContextBudget:
    window: int = 64_000          # your working limit, far below the model's 1.05M
    output_reserve: int = 25_000  # reasoning + answer

    @property
    def available_input(self) -> int:
        return self.window - self.output_reserve


class ContextManager:
    def __init__(self, budget: ContextBudget | None = None, *, keep_last: int = 2) -> None:
        self.budget, self.keep_last = budget or ContextBudget(), keep_last

    def used(self, messages: list[AnyMessage]) -> int:
        return sum(count_tokens(m.text) for m in messages)

    def clear_tool_results(self, messages: list[AnyMessage], keep_last: int | None = None) -> list:
        keep = self.keep_last if keep_last is None else keep_last
        tool_idx = [i for i, m in enumerate(messages) if isinstance(m, ToolMessage)]
        old = set(tool_idx[: len(tool_idx) - keep])  # same ids stay, so call/result pairs stay valid
        return [m.model_copy(update={"content": CLEARED.format(name=m.name, n=count_tokens(m.text))})
                if i in old and count_tokens(m.text) > 200 else m for i, m in enumerate(messages)]

    def fit(self, messages: list[AnyMessage]) -> list[AnyMessage]:
        """The view for this model call. State keeps the full history; only the view shrinks."""
        if self.used(messages) <= self.budget.available_input:
            return messages
        return self.clear_tool_results(messages)
