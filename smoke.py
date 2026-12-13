"""Run after setup-agent.sh to exercise the actual plugin transport and model."""
import asyncio
import json
from pathlib import Path
import wave

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    manifest = json.loads(Path("plugins/scene-voice/.mcp.json").read_text())
    params = StdioServerParameters(**manifest["mcpServers"]["scene-voice"])
    async with stdio_client(params) as streams, ClientSession(*streams) as session:
        await session.initialize()
        assert "render_audio" in [t.name for t in (await session.list_tools()).tools]
        for script in [Path("story.txt").read_text(), json.loads(Path("dialogue.json").read_text())]:
            result = await session.call_tool("render_audio", {"script": script})
            assert not result.isError, result.content
            data = json.loads(result.content[0].text)
            with wave.open(data["path"]) as audio:
                assert audio.getframerate() == 24000 and data["seconds"] > 0
                assert any(audio.readframes(audio.getnframes()))
            print(data)


if __name__ == "__main__":
    asyncio.run(main())
