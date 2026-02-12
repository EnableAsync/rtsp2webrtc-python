import asyncio
import json
import logging
import pathlib

import yaml
from aiohttp import web

import rtc
from stream_manager import StreamManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ROOT = pathlib.Path(__file__).parent
CONFIG_PATH = ROOT / "config.yaml"

managers: dict[str, StreamManager] = {}
config: dict = {}


def load_config():
    global config
    with open(CONFIG_PATH) as f:
        config = yaml.safe_load(f)


async def index(_request):
    return web.FileResponse(ROOT / "static" / "index.html")


async def api_streams(_request):
    streams = []
    for sid, s in config.get("streams", {}).items():
        streams.append({"id": sid, "name": s.get("name", sid)})
    return web.json_response(streams)


async def api_ice_servers(_request):
    servers = config.get("webrtc", {}).get("ice_servers", [])
    return web.json_response(servers)


async def api_offer(request):
    body = await request.json()
    stream_id = body.get("stream_id")
    sdp = body.get("sdp")
    type_ = body.get("type")

    if not stream_id or not sdp or not type_:
        return web.json_response({"error": "missing fields"}, status=400)

    mgr = managers.get(stream_id)
    if not mgr:
        return web.json_response({"error": "unknown stream"}, status=404)

    ice_servers = config.get("webrtc", {}).get("ice_servers", [])
    try:
        answer = await rtc.create_peer_connection(mgr, sdp, type_, ice_servers)
    except Exception as e:
        logger.error("create PC failed: %s", e)
        return web.json_response({"error": str(e)}, status=500)

    return web.json_response({"sdp": answer.sdp, "type": answer.type})


async def on_startup(app):
    streams = config.get("streams", {})
    for sid, s in streams.items():
        mgr = StreamManager(sid, s["url"])
        managers[sid] = mgr
        await mgr.start()
    logger.info("started %d stream(s)", len(managers))


async def on_shutdown(app):
    for mgr in managers.values():
        await mgr.stop()
    await rtc.close_all()
    logger.info("shutdown complete")


def main():
    load_config()
    app = web.Application()
    app.on_startup.append(on_startup)
    app.on_shutdown.append(on_shutdown)
    app.router.add_get("/", index)
    app.router.add_get("/api/streams", api_streams)
    app.router.add_get("/api/ice-servers", api_ice_servers)
    app.router.add_post("/api/offer", api_offer)

    host = config.get("server", {}).get("host", "0.0.0.0")
    port = config.get("server", {}).get("port", 8080)
    web.run_app(app, host=host, port=port)


if __name__ == "__main__":
    main()
