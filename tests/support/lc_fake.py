"""Minimal LangChain chat model used to unit-test the bridge (D9/T10)."""

from __future__ import annotations

from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field


class LcFakeChatModel(BaseChatModel):
    """A deterministic ``BaseChatModel`` supporting tools and structured output."""

    model_name: str = "fake-lc"
    texts: list[str] = Field(default_factory=list)
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    usage: dict[str, int] = Field(
        default_factory=lambda: {"input_tokens": 10, "output_tokens": 3, "total_tokens": 13}
    )
    structured: dict[str, Any] | None = None
    fail_with: BaseException | None = None
    invocations: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)
    structured_calls: list[dict[str, Any]] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-lc"

    def bind_tools(self, tools: Any, **kwargs: Any) -> LcFakeChatModel:
        self.bound_tools = list(tools)
        return self

    def with_structured_output(
        self, schema: Any, *, include_raw: bool = False, **kwargs: Any
    ) -> RunnableLambda[Any, Any]:
        self.structured_calls.append({"schema": schema, "kwargs": kwargs, "raw": include_raw})

        def _run(_input: Any) -> Any:
            content = self.texts.pop(0) if self.texts else ""
            raw = AIMessage(content=content)
            if not include_raw:
                return self.structured
            return {"raw": raw, "parsed": self.structured, "parsing_error": None}

        return RunnableLambda(_run)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del stop, run_manager, kwargs
        self.invocations.append(list(messages))
        if self.fail_with is not None:
            raise self.fail_with
        content = self.texts.pop(0) if self.texts else ""
        message = AIMessage(
            content=content,
            tool_calls=list(self.tool_calls),
            usage_metadata={  # type: ignore[arg-type]
                "input_tokens": self.usage["input_tokens"],
                "output_tokens": self.usage["output_tokens"],
                "total_tokens": self.usage["total_tokens"],
            },
        )
        return ChatResult(generations=[ChatGeneration(message=message)])
