"""Drive real Ingress handlers over stdio without any listening port."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

import httpx

import server


async def serve():
    transport = httpx.ASGITransport(app=server.app, client=("172.30.32.2", 443))
    with tempfile.TemporaryDirectory() as work:
        server.DATA = Path(work)
        (server.DATA / "options.json").write_text('{"gateways":[]}')
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"x-remote-user-id": "fixture"},
        ) as client:
            for line in sys.stdin:
                req = json.loads(line)
                result = await client.request(**req)
                print(
                    json.dumps({"status": result.status_code, "body": result.text}),
                    flush=True,
                )


if __name__ == "__main__":
    asyncio.run(serve())
