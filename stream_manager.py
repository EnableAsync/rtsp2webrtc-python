import asyncio
import logging

from aiortc.contrib.media import MediaPlayer, MediaRelay

logger = logging.getLogger(__name__)


class StreamManager:
    def __init__(self, stream_id: str, rtsp_url: str):
        self.stream_id = stream_id
        self.rtsp_url = rtsp_url
        self.player: MediaPlayer | None = None
        self.relay: MediaRelay = MediaRelay()
        self._monitor_task: asyncio.Task | None = None

    async def start(self):
        self._create_player()
        self._monitor_task = asyncio.create_task(self._monitor())
        logger.info("[%s] started, url=%s", self.stream_id, self.rtsp_url)

    def _create_player(self):
        if self.player:
            try:
                self.player._stop()
            except Exception:
                pass
        self.player = MediaPlayer(
            self.rtsp_url,
            options={"rtsp_transport": "tcp"},
            timeout=10,
        )
        self.relay = MediaRelay()

    def subscribe_video(self):
        if not self.player or not self.player.video:
            raise RuntimeError(f"Stream {self.stream_id} not available")
        return self.relay.subscribe(self.player.video)

    def subscribe_audio(self):
        if self.player and self.player.audio:
            return self.relay.subscribe(self.player.audio)
        return None

    async def _monitor(self):
        backoff = 2
        while True:
            await asyncio.sleep(5)
            try:
                if self.player and self.player.video:
                    await asyncio.wait_for(
                        self.player.video.recv(), timeout=3.0
                    )
                    backoff = 2
            except asyncio.CancelledError:
                return
            except Exception:
                logger.warning("[%s] stream down, reconnect in %ds", self.stream_id, backoff)
                await asyncio.sleep(backoff)
                try:
                    self._create_player()
                    logger.info("[%s] reconnected", self.stream_id)
                    backoff = 2
                except Exception as e:
                    logger.error("[%s] reconnect failed: %s", self.stream_id, e)
                    backoff = min(backoff * 2, 60)

    async def stop(self):
        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
        if self.player:
            try:
                self.player._stop()
            except Exception:
                pass
        logger.info("[%s] stopped", self.stream_id)
