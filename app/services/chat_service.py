import asyncio
import uuid
from typing import Any

from fastapi import HTTPException
from google import genai
from google.genai import types

from app.config.logging import logger
from app.config.settings import settings
from app.mcp.server import (
    get_activity_report,
    get_burndown_report,
    get_project_members,
    get_project_summary,
    get_velocity_report,
)

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.5-flash"]

TOOLS = [
    get_burndown_report,
    get_velocity_report,
    get_activity_report,
    get_project_summary,
    get_project_members,
]

TOOL_REGISTRY = {fn.__name__: fn for fn in TOOLS}

SYSTEM_PROMPT = """You are a DevBoard analytics assistant. You ONLY answer questions about project analytics.

You can help with:
- Burndown charts and sprint progress
- Team velocity and throughput
- User activity and contributions
- Project status summaries

Rules:
- When you need data from multiple tools, call all of them in a single turn, not one at a time.
- Never show UUIDs, IDs, or raw identifiers in your responses. Use names instead.
- If the user asks about anything else, refuse politely and redirect them to analytics questions.
- Always use the available tools to fetch real data before answering."""


class ChatService:
    def __init__(self):
        self._client = genai.Client(api_key=settings.GEMINI_API_KEY.get_secret_value())
        self._config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            tools=TOOLS,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(
                disable=True
            ),
        )

    async def chat(self, message: str, project_id: uuid.UUID) -> str:
        """Send a message and return Gemini's response, using analytics tools
        as needed."""

        for model in MODELS:
            try:
                chat = self._client.aio.chats.create(model=model, config=self._config)
                response = await chat.send_message(
                    f"Project ID: {project_id}\n\n{message}"
                )

                while response.function_calls:
                    results = await asyncio.gather(
                        *[
                            self._call_tool(fc.name, dict(fc.args))
                            for fc in response.function_calls
                        ]
                    )

                    tool_parts = [
                        types.Part(
                            function_response=types.FunctionResponse(
                                name=fc.name,
                                response={"result": result},
                            )
                        )
                        for fc, result in zip(response.function_calls, results)
                    ]

                    response = await chat.send_message(tool_parts)

                return response.text

            except Exception as e:
                logger.warning(f"Model '{model}' failed, trying next. Error: {e}")

        logger.error("All Gemini models failed.")
        raise RuntimeError("Analytics service is temporarily unavailable.")

    async def _call_tool(self, name: str, args: dict[str, Any]) -> Any:
        """Execute a tool by name and return the result, or an error dict if it fails."""

        tool_fn = TOOL_REGISTRY.get(name)
        if not tool_fn:
            logger.warning(f"Unknown tool requested: {name}")
            return {"error": f"Unknown tool: {name}"}
        try:
            logger.info(f"Calling tool '{name}' with args: {args}")
            result = await tool_fn(**args)
            logger.info(f"Tool '{name}' completed successfully")
            return result
        except HTTPException as e:
            logger.warning(f"Tool '{name}' returned HTTP error: {e.detail}")
            return {"error": e.detail}
        except Exception as e:
            logger.error(f"Tool '{name}' failed unexpectedly: {e}")
            return {"error": "Tool execution failed"}
