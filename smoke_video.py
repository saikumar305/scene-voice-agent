"""Send an actual create_video request through the installed plugin transport."""

import argparse
import asyncio
import json
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def smoke(script, library, transcribe):
    manifest = json.loads(Path("plugins/scene-voice/.mcp.json").read_text())
    params = StdioServerParameters(**manifest["mcpServers"]["scene-voice"])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        names = [t.name for t in (await session.list_tools()).tools]
        assert "create_video" in names, names
        args = {"library": library, "script": script.read_text(), "transcribe": transcribe}
        result = await session.call_tool("create_video", args)
        if result.isError:
            raise RuntimeError(result.content)
        data = json.loads(result.content[0].text)
        assert Path(data["video"]).stat().st_size > 0
        print(json.dumps(data, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path)
    parser.add_argument("library")
    parser.add_argument("--transcribe", action="store_true")
    args = parser.parse_args()
    asyncio.run(smoke(args.script, args.library, args.transcribe))
