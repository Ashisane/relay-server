"""Client model representing a connected player."""

from dataclasses import dataclass, field
from asyncio import Transport
from typing import Optional
import time


@dataclass
class ConnectedClient:
    """Represents a client connected to the relay server."""
    
    client_id: str
    player_name: str
    tcp_transport: Transport
    
    # UDP binding (set when first UDP packet received)
    udp_addr: Optional[tuple[str, int]] = None
    
    # Room association
    room_id: Optional[str] = None
    is_host: bool = False
    
    # Connection health
    last_heartbeat: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    
    # Rate limiting
    packet_timestamps: list[float] = field(default_factory=list)
    
    # Sequence tracking for UDP
    last_input_seq: int = -1
    last_snapshot_seq: int = -1
    
    # Metrics
    packets_sent: int = 0
    packets_received: int = 0
    bytes_sent: int = 0
    bytes_received: int = 0
    
    # TCP buffer for incomplete messages
    tcp_buffer: bytes = field(default_factory=bytes)
    
    def update_heartbeat(self) -> None:
        """Update the last heartbeat timestamp."""
        self.last_heartbeat = time.time()
        self.last_activity = time.time()
    
    def update_activity(self) -> None:
        """Update the last activity timestamp."""
        self.last_activity = time.time()
    
    def is_rate_limited(self, rate_limit_pps: int, window_seconds: float = 1.0) -> bool:
        """
        Check if the client is currently rate limited.
        Uses a sliding window approach.
        
        Args:
            rate_limit_pps: Maximum packets per second allowed
            window_seconds: Time window to check (default 1 second)
            
        Returns:
            True if client has exceeded rate limit
        """
        current_time = time.time()
        cutoff_time = current_time - window_seconds
        
        # Clean old timestamps
        self.packet_timestamps = [
            ts for ts in self.packet_timestamps 
            if ts > cutoff_time
        ]
        
        return len(self.packet_timestamps) >= rate_limit_pps
    
    def record_packet(self) -> None:
        """Record a packet reception for rate limiting."""
        self.packet_timestamps.append(time.time())
        self.packets_received += 1
        self.update_activity()
    
    def check_sequence(self, seq_num: int, is_input: bool = True) -> bool:
        """
        Check if sequence number is valid (not old/duplicate).
        
        Args:
            seq_num: The sequence number to check
            is_input: True for input packets, False for snapshots
            
        Returns:
            True if sequence is valid and should be processed
        """
        if is_input:
            if seq_num <= self.last_input_seq:
                return False
            self.last_input_seq = seq_num
        else:
            if seq_num <= self.last_snapshot_seq:
                return False
            self.last_snapshot_seq = seq_num
        return True
    
    def __hash__(self) -> int:
        return hash(self.client_id)
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, ConnectedClient):
            return False
        return self.client_id == other.client_id
