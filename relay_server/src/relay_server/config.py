"""Configuration management using pydantic-settings."""

from pydantic_settings import BaseSettings
from pydantic import Field
from functools import lru_cache


class ServerConfig(BaseSettings):
    """Server configuration loaded from environment variables."""
    
    # Server Ports
    tcp_port: int = Field(default=9000, description="TCP port for room management")
    udp_port: int = Field(default=9001, description="UDP port for game data")
    http_port: int = Field(default=8080, description="HTTP port for health/metrics")
    
    # Heartbeat Settings
    heartbeat_interval: float = Field(default=5.0, description="Seconds between heartbeats")
    heartbeat_timeout: float = Field(default=15.0, description="Seconds before client is considered disconnected")
    
    # Packet Limits
    max_packet_size: int = Field(default=65536, description="Maximum packet size in bytes")
    rate_limit_pps: int = Field(default=100, description="Maximum packets per second per client")
    
    # World Bounds
    world_bounds_min_x: float = Field(default=0.0, description="Minimum X coordinate")
    world_bounds_min_y: float = Field(default=0.0, description="Minimum Y coordinate")
    world_bounds_max_x: float = Field(default=100.0, description="Maximum X coordinate")
    world_bounds_max_y: float = Field(default=100.0, description="Maximum Y coordinate")
    
    # Room Settings
    room_timeout: int = Field(default=1800, description="Seconds before inactive room is closed")
    max_players_per_room: int = Field(default=10, description="Maximum players per room")
    
    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    
    # Stale Packet Threshold
    stale_packet_threshold: float = Field(default=5.0, description="Seconds after which a packet is considered stale")
    
    # Bind Address
    bind_address: str = Field(default="0.0.0.0", description="Address to bind servers to")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
    
    @property
    def world_bounds(self) -> tuple[float, float, float, float]:
        """Return world bounds as (min_x, min_y, max_x, max_y)."""
        return (
            self.world_bounds_min_x,
            self.world_bounds_min_y,
            self.world_bounds_max_x,
            self.world_bounds_max_y,
        )


@lru_cache()
def get_config() -> ServerConfig:
    """Get cached server configuration."""
    return ServerConfig()
