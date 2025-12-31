"""Room model representing a game room with host and regular clients."""

from dataclasses import dataclass, field
from typing import Set
import time


@dataclass
class Room:
    """Represents a game room managed by the relay server."""
    
    room_id: str
    host_client_id: str
    
    # Regular (non-host) clients in this room
    regular_clients: Set[str] = field(default_factory=set)
    
    # Timestamps
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    
    # Configuration
    max_players: int = 10
    
    @property
    def all_client_ids(self) -> Set[str]:
        """Get all client IDs in this room (host + regular)."""
        return {self.host_client_id} | self.regular_clients
    
    @property
    def player_count(self) -> int:
        """Get total number of players in the room."""
        return 1 + len(self.regular_clients)
    
    @property
    def is_full(self) -> bool:
        """Check if the room has reached max capacity."""
        return self.player_count >= self.max_players
    
    def add_regular_client(self, client_id: str) -> bool:
        """
        Add a regular client to the room.
        
        Args:
            client_id: The client ID to add
            
        Returns:
            True if client was added, False if room is full or client already exists
        """
        if self.is_full:
            return False
        if client_id in self.all_client_ids:
            return False
        
        self.regular_clients.add(client_id)
        self.update_activity()
        return True
    
    def remove_client(self, client_id: str) -> bool:
        """
        Remove a client from the room.
        
        Args:
            client_id: The client ID to remove
            
        Returns:
            True if client was removed, False if client wasn't in room
        """
        if client_id in self.regular_clients:
            self.regular_clients.discard(client_id)
            self.update_activity()
            return True
        return False
    
    def is_host(self, client_id: str) -> bool:
        """Check if the given client is the host of this room."""
        return client_id == self.host_client_id
    
    def update_activity(self) -> None:
        """Update the last activity timestamp."""
        self.last_activity = time.time()
    
    def is_stale(self, timeout_seconds: int) -> bool:
        """
        Check if the room has been inactive for too long.
        
        Args:
            timeout_seconds: Maximum inactivity time before room is stale
            
        Returns:
            True if room is stale and should be cleaned up
        """
        return time.time() - self.last_activity > timeout_seconds
    
    def __hash__(self) -> int:
        return hash(self.room_id)
    
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Room):
            return False
        return self.room_id == other.room_id
