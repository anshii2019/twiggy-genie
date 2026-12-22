import asyncio
import sys

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def check(base):
    async with httpx.AsyncClient(base_url=base) as http:
        http.headers["Authorization"] = (
            "Bearer "
            + (
                await http.post("/api/eval/token", json={"diet": "veg", "budget": 500})
            ).json()["token"]
        )
        async with streamable_http_client(base + "/mcp", http_client=http) as (
            read,
            write,
            _,
        ):
            async with ClientSession(read, write) as client:
                await client.initialize()
                tools = (await client.list_tools()).tools
                print([(t.name, bool(t.outputSchema)) for t in tools])

                async def call(name, **kw):
                    result = await client.call_tool(name, kw)
                    assert not result.isError, result.content
                    print(name, "OK")
                    return result.structuredContent

                await call("search_restaurants")
                await call("get_menu", restaurant_id="R001")
                await call("add_to_cart", dish_id="D0001")
                await call("view_cart")
                assert (
                    await client.call_tool("place_order", {"confirmation_id": "bad"})
                ).isError
                a = await call("preview_order")
                o = await call("place_order", confirmation_id=a["confirmation_id"])
                await call("track_order", order_id=o["order_id"])
                await call("cancel_order", order_id=o["order_id"])


asyncio.run(check(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"))
