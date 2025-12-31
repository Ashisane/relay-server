"""Main entry point for the relay server."""

import asyncio
import signal
import sys
from typing import Optional
import structlog

from relay_server.config import get_config
from relay_server.room_manager import RoomManager
from relay_server.heartbeat import HeartbeatManager
from relay_server.metrics import MetricsServer, get_metrics
from relay_server.network.tcp_server import TCPServer
from relay_server.network.udp_server import UDPServer


# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.dev.ConsoleRenderer(colors=True),
    ],
    wrapper_class=structlog.stdlib.BoundLogger,
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger(__name__)


class RelayServer:
    """
    Main relay server orchestrating all components.
    
    Manages TCP (room management), UDP (game data), 
    heartbeat, and metrics/health endpoints.
    """
    
    def __init__(self):
        self.config = get_config()
        
        # Core components
        self.room_manager = RoomManager()
        self.heartbeat_manager = HeartbeatManager()
        self.metrics_server = MetricsServer(self.room_manager)
        
        # Network servers
        self.tcp_server = TCPServer(
            self.room_manager,
            self.heartbeat_manager,
        )
        self.udp_server = UDPServer(
            self.room_manager,
            self.tcp_server.get_client,
        )
        
        # Shutdown event
        self._shutdown_event = asyncio.Event()
        
        logger.info(
            "RelayServer initialized",
            tcp_port=self.config.tcp_port,
            udp_port=self.config.udp_port,
            http_port=self.config.http_port,
        )
    
    async def start(self) -> None:
        """Start all server components."""
        logger.info("Starting relay server...")
        
        # Start all components
        await self.metrics_server.start()
        await self.tcp_server.start()
        await self.udp_server.start()
        await self.heartbeat_manager.start()
        await self.room_manager.start_cleanup_task()
        
        logger.info(
            "Relay server started",
            tcp=f"{self.config.bind_address}:{self.config.tcp_port}",
            udp=f"{self.config.bind_address}:{self.config.udp_port}",
            http=f"{self.config.bind_address}:{self.config.http_port}",
        )
        
        # Log startup banner
        print("\n" + "=" * 50)
        print("  RELAY SERVER RUNNING")
        print("=" * 50)
        print(f"  TCP (Room Management): {self.config.bind_address}:{self.config.tcp_port}")
        print(f"  UDP (Game Data):       {self.config.bind_address}:{self.config.udp_port}")
        print(f"  HTTP (Health/Metrics): {self.config.bind_address}:{self.config.http_port}")
        print("=" * 50)
        print("  Endpoints:")
        print(f"    Health: http://localhost:{self.config.http_port}/health")
        print(f"    Metrics: http://localhost:{self.config.http_port}/metrics")
        print("=" * 50 + "\n")
    
    async def stop(self) -> None:
        """Stop all server components."""
        logger.info("Stopping relay server...")
        
        # Stop in reverse order
        await self.room_manager.stop_cleanup_task()
        await self.heartbeat_manager.stop()
        await self.udp_server.stop()
        await self.tcp_server.stop()
        await self.metrics_server.stop()
        
        logger.info("Relay server stopped")
    
    async def run_forever(self) -> None:
        """Run the server until shutdown signal."""
        await self.start()
        
        # Wait for shutdown
        await self._shutdown_event.wait()
        
        await self.stop()
    
    def request_shutdown(self) -> None:
        """Request server shutdown."""
        logger.info("Shutdown requested")
        self._shutdown_event.set()


def setup_signal_handlers(server: RelayServer) -> None:
    """Set up signal handlers for graceful shutdown."""
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("Received shutdown signal")
        server.request_shutdown()
    
    # Handle SIGINT (Ctrl+C) and SIGTERM
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, signal_handler)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass


async def async_main() -> None:
    """Async main function."""
    config = get_config()
    
    # Log configuration
    logger.info(
        "Server configuration",
        tcp_port=config.tcp_port,
        udp_port=config.udp_port,
        http_port=config.http_port,
        heartbeat_interval=config.heartbeat_interval,
        heartbeat_timeout=config.heartbeat_timeout,
        max_packet_size=config.max_packet_size,
        rate_limit_pps=config.rate_limit_pps,
        room_timeout=config.room_timeout,
        max_players=config.max_players_per_room,
    )
    
    # Create and run server
    server = RelayServer()
    
    # Set up signal handlers
    setup_signal_handlers(server)
    
    # Handle Windows Ctrl+C
    if sys.platform == "win32":
        async def windows_signal_handler():
            while True:
                try:
                    await asyncio.sleep(0.5)
                except asyncio.CancelledError:
                    break
        
        # Don't block on this
        asyncio.create_task(windows_signal_handler())
    
    try:
        await server.run_forever()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received")
        await server.stop()


def main() -> None:
    """Main entry point."""
    try:
        asyncio.run(async_main())
    except KeyboardInterrupt:
        print("\nShutdown complete.")
    except Exception as e:
        logger.error("Fatal error", error=str(e))
        sys.exit(1)


if __name__ == "__main__":
    main()