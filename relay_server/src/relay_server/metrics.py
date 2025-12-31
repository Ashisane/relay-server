"""Metrics collection and HTTP endpoints."""

import asyncio
from aiohttp import web
import time
from typing import Dict
from dataclasses import dataclass, field
import structlog

from relay_server.config import get_config


logger = structlog.get_logger(__name__)


@dataclass
class ServerMetrics:
    """In-memory metrics storage."""
    
    # Connection metrics
    tcp_connections_total: int = 0
    tcp_connections_active: int = 0
    udp_clients_active: int = 0
    
    # Room metrics
    rooms_created_total: int = 0
    rooms_active: int = 0
    
    # Packet metrics
    tcp_packets_received: int = 0
    tcp_packets_sent: int = 0
    udp_packets_received: int = 0
    udp_packets_sent: int = 0
    
    # Validation metrics
    packets_dropped_rate_limit: int = 0
    packets_dropped_duplicate: int = 0
    packets_dropped_stale: int = 0
    packets_dropped_invalid: int = 0
    
    # Bandwidth (bytes)
    tcp_bytes_received: int = 0
    tcp_bytes_sent: int = 0
    udp_bytes_received: int = 0
    udp_bytes_sent: int = 0
    
    # Timing
    start_time: float = field(default_factory=time.time)
    
    @property
    def uptime_seconds(self) -> float:
        """Get server uptime in seconds."""
        return time.time() - self.start_time
    
    def to_dict(self) -> Dict:
        """Convert metrics to dictionary."""
        return {
            "connections": {
                "tcp_total": self.tcp_connections_total,
                "tcp_active": self.tcp_connections_active,
                "udp_active": self.udp_clients_active,
            },
            "rooms": {
                "created_total": self.rooms_created_total,
                "active": self.rooms_active,
            },
            "packets": {
                "tcp_received": self.tcp_packets_received,
                "tcp_sent": self.tcp_packets_sent,
                "udp_received": self.udp_packets_received,
                "udp_sent": self.udp_packets_sent,
            },
            "dropped": {
                "rate_limit": self.packets_dropped_rate_limit,
                "duplicate": self.packets_dropped_duplicate,
                "stale": self.packets_dropped_stale,
                "invalid": self.packets_dropped_invalid,
            },
            "bandwidth": {
                "tcp_received_bytes": self.tcp_bytes_received,
                "tcp_sent_bytes": self.tcp_bytes_sent,
                "udp_received_bytes": self.udp_bytes_received,
                "udp_sent_bytes": self.udp_bytes_sent,
            },
            "uptime_seconds": self.uptime_seconds,
        }


# Global metrics instance
_metrics = ServerMetrics()


def get_metrics() -> ServerMetrics:
    """Get global metrics instance."""
    return _metrics


def reset_metrics() -> None:
    """Reset metrics (for testing)."""
    global _metrics
    _metrics = ServerMetrics()


class MetricsServer:
    """HTTP server for health checks and metrics."""
    
    def __init__(self, room_manager=None):
        self.config = get_config()
        self.room_manager = room_manager
        self.app = web.Application()
        self.runner: web.AppRunner | None = None
        self.site: web.TCPSite | None = None
        
        # Set up routes
        self.app.router.add_get("/health", self.health_handler)
        self.app.router.add_get("/metrics", self.metrics_handler)
        self.app.router.add_get("/", self.root_handler)
        
        logger.info(
            "MetricsServer initialized",
            port=self.config.http_port,
        )
    
    async def start(self) -> None:
        """Start the HTTP server."""
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        
        self.site = web.TCPSite(
            self.runner,
            self.config.bind_address,
            self.config.http_port,
        )
        await self.site.start()
        
        logger.info(
            "HTTP server started",
            address=self.config.bind_address,
            port=self.config.http_port,
        )
    
    async def stop(self) -> None:
        """Stop the HTTP server."""
        if self.runner:
            await self.runner.cleanup()
            logger.info("HTTP server stopped")
    
    async def root_handler(self, request: web.Request) -> web.Response:
        """Root endpoint."""
        return web.json_response({
            "service": "relay-server",
            "version": "0.1.0",
            "endpoints": ["/health", "/metrics"],
        })
    
    async def health_handler(self, request: web.Request) -> web.Response:
        """Health check endpoint for load balancers."""
        metrics = get_metrics()
        
        # Basic health: server is running
        health_data = {
            "status": "healthy",
            "uptime_seconds": metrics.uptime_seconds,
            "rooms": metrics.rooms_active,
            "clients": metrics.tcp_connections_active,
        }
        
        # Add room manager stats if available
        if self.room_manager:
            health_data["rooms"] = self.room_manager.room_count
            health_data["clients"] = self.room_manager.client_count
        
        return web.json_response(health_data)
    
    async def metrics_handler(self, request: web.Request) -> web.Response:
        """Detailed metrics endpoint."""
        metrics = get_metrics()
        data = metrics.to_dict()
        
        # Add room manager stats if available
        if self.room_manager:
            data["rooms"]["active"] = self.room_manager.room_count
        
        return web.json_response(data)
