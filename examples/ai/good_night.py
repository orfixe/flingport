# SPDX-License-Identifier: MIT
"""Good night: the TV gets quieter and turns itself off later. No AI, only Flingport's MCP server.

    pip install "mcp>=2.3,<3"
    python good_night.py                         the installed Flingport
    python good_night.py C:\\path\\Fling.exe mcp   another command that starts the server

Flingport has to allow it: Settings → Commands and AI → Other programs."""
import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

VOLUME, MINUTES = 15, 45


async def main(command: list[str]) -> int:
    server = StdioServerParameters(command=command[0], args=command[1:], env=dict(os.environ))
    async with stdio_client(server) as (read, write), ClientSession(read, write) as flingport:
        await flingport.initialize()
        for action, args in (("set_volume", {"level": VOLUME}), ("sleep_timer", {"minutes": MINUTES})):
            result = await flingport.call_tool(action, args)
            print(json.loads(result.content[0].text)["message"])
            if result.is_error:
                return 1
    return 0


if __name__ == "__main__":
    installed = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Fling\Fling.exe")
    sys.exit(asyncio.run(main(sys.argv[1:] or [installed, "mcp"])))
