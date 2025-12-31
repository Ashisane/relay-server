"""Heartbeat system for connection health monitoring."""

import asyncio
from typing import Dict, Callable, Awaitable, Optional
import time
import structlog

from relay_server.models.packets import HeartbeatPacket, HeartbeatResponsePacket
from relay_server.config import get_config


logger = structlog.get_logger(__name__)


class HeartbeatManager:
    """
    Manages heartbeat pings for connection health monitoring.
    
    Sends periodic heartbeats to all connected clients and
    tracks which clients have become unresponsive.
    """
    
    def __init__(self):
        self.config = get_config()
        
        # Client heartbeat tracking: client_id -> last_response_time
        self._last_response: Dict[str, float] = {}
        
        # Pending heartbeats: client_id -> send_time (for RTT calculation)
        self._pending: Dict[str, float] = {}
        
        # RTT tracking: client_id -> latest_rtt_ms
        self._rtt: Dict[str, float] = {}
        
        # Callback for sending heartbeats
        self._send_callback: Optional[Callable[[str, HeartbeatPacket], Awaitable[None]]] = None
        
        # Callback for handling timeouts
        self._timeout_callback: Optional[Callable[[str], Awaitable[None]]] = None
        
        # Heartbeat task
        self._task: Optional[asyncio.Task] = None
        
        logger.info(
            "HeartbeatManager initialized",
            interval=self.config.heartbeat_interval,
            timeout=self.config.heartbeat_timeout,
        )
    
    def set_callbacks(
        self,
        send_callback: Callable[[str, HeartbeatPacket], Awaitable[None]],
        timeout_callback: Callable[[str], Awaitable[None]],
    ) -> None:
        """Set callbacks for heartbeat operations."""
        self._send_callback = send_callback
        self._timeout_callback = timeout_callback
    
    def register_client(self, client_id: str) -> None:
        """Register a new client for heartbeat tracking."""
        current_time = time.time()
        self._last_response[client_id] = current_time
        logger.debug("Client registered for heartbeat", client_id=client_id)
    
    def unregister_client(self, client_id: str) -> None:
        """Unregister a client from heartbeat tracking."""
        self._last_response.pop(client_id, None)
        self._pending.pop(client_id, None)
        self._rtt.pop(client_id, None)
        logger.debug("Client unregistered from heartbeat", client_id=client_id)
    
    def record_response(self, client_id: str) -> Optional[float]:
        """
        Record a heartbeat response from a client.
        
        Args:
            client_id: The client who responded
            
        Returns:
            RTT in milliseconds if calculable, None otherwise
        """
        current_time = time.time()
        self._last_response[client_id] = current_time
        
        # Calculate RTT if we have a pending heartbeat
        rtt_ms = None
        if client_id in self._pending:
            send_time = self._pending.pop(client_id)
            rtt_ms = (current_time - send_time) * 1000
            self._rtt[client_id] = rtt_ms
            logger.debug(
                "Heartbeat response received",
                client_id=client_id,
                rtt_ms=rtt_ms,
            )
        
        return rtt_ms
    
    def get_rtt(self, client_id: str) -> Optional[float]:
        """Get the latest RTT for a client in milliseconds."""
        return self._rtt.get(client_id)
    
    def is_client_alive(self, client_id: str) -> bool:
        """Check if a client is considered alive."""
        if client_id not in self._last_response:
            return False
        
        last_response = self._last_response[client_id]
        return time.time() - last_response < self.config.heartbeat_timeout
    
    async def start(self) -> None:
        """Start the heartbeat loop."""
        if self._task is None:
            self._task = asyncio.create_task(self._heartbeat_loop())
            logger.info("Heartbeat loop started")
    
    async def stop(self) -> None:
        """Stop the heartbeat loop."""
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
            logger.info("Heartbeat loop stopped")
    
    async def _heartbeat_loop(self) -> None:
        """Main heartbeat loop."""
        while True:
            try:
                await asyncio.sleep(self.config.heartbeat_interval)
                await self._check_all_clients()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in heartbeat loop", error=str(e))
    
    async def _check_all_clients(self) -> None:
        """Check all clients and send heartbeats / handle timeouts."""
        current_time = time.time()
        timeout_threshold = current_time - self.config.heartbeat_timeout
        
        # Check for timeouts
        timed_out = []
        for client_id, last_response in list(self._last_response.items()):
            if last_response < timeout_threshold:
                timed_out.append(client_id)
        
        # Handle timeouts
        for client_id in timed_out:
            logger.warning(
                "Client heartbeat timeout",
                client_id=client_id,
                last_response_ago=(current_time - self._last_response.get(client_id, 0)),
            )
            self.unregister_client(client_id)
            
            if self._timeout_callback:
                try:
                    await self._timeout_callback(client_id)
                except Exception as e:
                    logger.error(
                        "Error in timeout callback",
                        client_id=client_id,
                        error=str(e),
                    )
        
        # Send heartbeats to all active clients
        if self._send_callback:
            heartbeat = HeartbeatPacket()
            for client_id in list(self._last_response.keys()):
                try:
                    self._pending[client_id] = current_time
                    await self._send_callback(client_id, heartbeat)
                except Exception as e:
                    logger.error(
                        "Error sending heartbeat",
                        client_id=client_id,
                        error=str(e),
                    )
    
    @property
    def active_client_count(self) -> int:
        """Get number of clients being tracked."""
        return len(self._last_response)
