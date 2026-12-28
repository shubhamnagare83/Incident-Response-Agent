"""A small synchronous wrapper around the MCP stdio client.

The MCP session lives in one asyncio task on a background thread; callers hand it requests through a queue.
"""
import asyncio
import atexit
import concurrent.futures
import json
import os
import sys
import threading
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


class McpClient:
    def __init__(self):
        self._loop = asyncio.new_event_loop()
        self._ready = concurrent.futures.Future()
        self._queue = None
        self._closed = False
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._thread.start()
        self._task = asyncio.run_coroutine_threadsafe(self._serve(), self._loop)
        self._ready.result(timeout=60)
        atexit.register(self.close)

    async def _serve(self):
        env = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}  # the server needs no key
        params = StdioServerParameters(command=sys.executable, args=["-m", "server"], cwd=str(ROOT), env=env)
        try:
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    self._queue = asyncio.Queue()
                    self._ready.set_result(True)
                    while True:
                        job = await self._queue.get()
                        if job is None:
                            return
                        make, future = job
                        try:
                            future.set_result(await make(session))
                        except Exception as exc:  # hand the error back to the caller
                            future.set_exception(exc)
        except Exception as exc:
            if not self._ready.done():
                self._ready.set_exception(exc)
            raise

    def _run(self, make):
        future = concurrent.futures.Future()
        self._loop.call_soon_threadsafe(self._queue.put_nowait, (make, future))
        return future.result(timeout=120)

    def list_tools(self):
        return self._run(lambda s: s.list_tools()).tools

    def read_resources(self):
        async def read_all(session):
            texts = []
            for resource in (await session.list_resources()).resources:
                result = await session.read_resource(resource.uri)
                texts.append(result.contents[0].text)
            return texts
        return self._run(read_all)

    def get_prompt(self, name, arguments):
        return self._run(lambda s: s.get_prompt(name, arguments)).messages[0].content.text

    def call(self, name, arguments):
        """Returns (ok, data). Errors come back as {"error": message} for the model to read."""
        result = self._run(lambda s: s.call_tool(name, arguments))
        text = "\n".join(c.text for c in result.content if getattr(c, "text", None))
        if result.isError:
            return False, {"error": text}
        data = result.structuredContent
        if data is None:
            data = json.loads(text) if text else {}
        elif set(data) == {"result"}:
            data = data["result"]
        return True, data

    def close(self):
        if self._closed or self._queue is None:
            return
        self._closed = True
        self._loop.call_soon_threadsafe(self._queue.put_nowait, None)
        try:
            self._task.result(timeout=10)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
