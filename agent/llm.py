"""The model behind the agent. Anything with generate(system, history, tools) can replace it."""
import os
import time
from dataclasses import dataclass, field

DEFAULT_MODEL = "gemini-3.5-flash-lite"


@dataclass
class Reply:
    text: str = ""
    calls: list = field(default_factory=list)  # [(name, args)]
    raw: object = None  # the provider's own message, sent back unchanged (keeps thought signatures)


class GeminiLLM:
    def __init__(self):
        from google import genai

        if not os.environ.get("GEMINI_API_KEY"):
            raise RuntimeError("GEMINI_API_KEY is not set. Copy .env.example to .env and add your key.")
        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        self.model = os.environ.get("GEMINI_MODEL") or DEFAULT_MODEL

    def generate(self, system, history, tools):
        import httpx
        from google.genai import errors, types

        contents = []
        for item in history:
            if item["role"] == "user":
                contents.append(types.Content(role="user", parts=[types.Part(text=item["text"])]))
            elif item["role"] == "model":
                contents.append(item["raw"] or types.Content(role="model", parts=[types.Part(text=item["text"])]))
            else:
                contents.append(types.Content(role="user", parts=[
                    types.Part.from_function_response(name=name, response={"result": result})
                    for name, result in item["results"]]))
        declarations = [types.FunctionDeclaration(name=t["name"], description=t["description"],
                                                  parameters_json_schema=t["schema"]) for t in tools]
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0,
            tools=[types.Tool(function_declarations=declarations)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        for wait in (5, 15, 30, 60, 60, None):
            try:
                response = self.client.models.generate_content(model=self.model, contents=contents, config=config)
                break
            except (errors.APIError, httpx.TransportError) as exc:
                code = getattr(exc, "code", None)  # network errors have none: retry them
                if wait is None or (code is not None and code not in (429, 500, 502, 503, 504)):
                    raise
                time.sleep(wait)  # free-tier rate limits
        content = response.candidates[0].content if response.candidates else None
        parts = (content.parts if content else None) or []
        return Reply(
            text="".join(p.text for p in parts if p.text and not p.thought).strip(),
            calls=[(p.function_call.name, dict(p.function_call.args or {})) for p in parts if p.function_call],
            raw=content if parts else None)
