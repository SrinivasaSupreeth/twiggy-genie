"""Which AI model is fastest for us today? Sends each one the same small question.

Run from the backend folder:  python -m app.check_models
"""
import asyncio
import os
import time

from openai import AsyncOpenAI

from . import database  # noqa: F401  (reads the .env file)
from .genie import LLM_URL, THINKING

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash",
          "gemini-helium", "gemini-4-hydrogen"]
SEARCH = {"type": "function", "function": {
    "name": "search_restaurants", "description": "Find dishes",
    "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_price": {"type": "integer"}}}}}


async def main():
    llm = AsyncOpenAI(api_key=os.getenv("LLM_API_KEY"), base_url=LLM_URL, max_retries=0, timeout=30)
    for model in MODELS:
        started = time.monotonic()
        try:
            async with asyncio.timeout(30):
                reply = await llm.chat.completions.create(
                    model=model, tools=[SEARCH], reasoning_effort=THINKING,
                    messages=[{"role": "user", "content": "Find me a dosa under 300 rupees"}])
            result = "used the tool" if reply.choices[0].message.tool_calls else "did NOT use the tool"
        except Exception as error:
            result = f"failed: {getattr(error, 'status_code', type(error).__name__)} {str(error)[:160]}"
        print(f"{model:24} {time.monotonic() - started:5.1f}s  {result}")


asyncio.run(main())
