"""Explicit local configuration. Mock is always used unless deliberately selected."""

import os

from engine.reasoning import MockProvider, OpenAIProvider


def configured_provider():
    choice = os.environ.get("PDIE_PROVIDER", "mock")
    if choice == "mock":
        return MockProvider()
    if choice == "openai":
        return OpenAIProvider(
            api_key=os.environ["OPENAI_API_KEY"], model=os.environ["PDIE_OPENAI_MODEL"]
        )
    raise ValueError("unknown_reasoning_provider")
