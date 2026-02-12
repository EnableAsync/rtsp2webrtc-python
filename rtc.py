import logging

from aiortc import RTCPeerConnection, RTCSessionDescription, RTCConfiguration, RTCIceServer

from stream_manager import StreamManager

logger = logging.getLogger(__name__)

_connections: set[RTCPeerConnection] = set()


async def create_peer_connection(
    stream_manager: StreamManager,
    offer_sdp: str,
    offer_type: str,
    ice_servers_cfg: list[dict],
) -> RTCSessionDescription:
    ice_servers = []
    for s in ice_servers_cfg:
        kwargs = {"urls": s["urls"]}
        if "username" in s:
            kwargs["username"] = s["username"]
        if "credential" in s:
            kwargs["credential"] = s["credential"]
        ice_servers.append(RTCIceServer(**kwargs))
    config = RTCConfiguration(iceServers=ice_servers)
    pc = RTCPeerConnection(config)
    _connections.add(pc)

    @pc.on("connectionstatechange")
    async def on_state():
        logger.info("PC state: %s", pc.connectionState)
        if pc.connectionState in ("failed", "closed"):
            await pc.close()
            _connections.discard(pc)

    video_track = stream_manager.subscribe_video()
    pc.addTrack(video_track)

    audio_track = stream_manager.subscribe_audio()
    if audio_track:
        pc.addTrack(audio_track)

    offer = RTCSessionDescription(sdp=offer_sdp, type=offer_type)
    await pc.setRemoteDescription(offer)
    answer = await pc.createAnswer()
    await pc.setLocalDescription(answer)

    return pc.localDescription


async def close_all():
    coros = [pc.close() for pc in list(_connections)]
    _connections.clear()
    for c in coros:
        try:
            await c
        except Exception:
            pass
