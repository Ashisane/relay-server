"""Room management with lifecycle handling."""

import uuid
import asyncio
from typing import Dict, Optional, List, Set, Callable, Awaitable
from dataclasses import dataclass
import time
import structlog

from relay_server.models.room import Room
from relay_server.models.client import ConnectedClient
from relay_server.models.packets import (
    RoomClosedNotification,
    PlayerJoinedNotification,
    PlayerLeftNotification,
    PlayerInfo,
)
from relay_server.config import get_config


logger = structlog.get_logger(__name__)


@dataclass
class RoomOperationResult:
    """Result of a room operation."""
    
    success: bool
    room_id: Optional[str] = None
    error: Optional[str] = None
    room: Optional[Room] = None


class RoomManager:
    """
    Manages room lifecycle and client associations.
    
    Thread-safe dictionary-based room storage.
    Handles create, join, leave, and destroy operations.
    """
    
    def __init__(self):
        self.config = get_config()
        
        # Room storage: room_id -> Room
        self._rooms: Dict[str, Room] = {}
        
        # Client to room mapping for fast lookups
        self._client_rooms: Dict[str, str] = {}
        
        # Cleanup task handle
        self._cleanup_task: Optional[asyncio.Task] = None
        
        # Lock for thread-safe operations
        self._lock = asyncio.Lock()
        
        # Callback for sending notifications (set by server)
        self._notify_callback: Optional[Callable[[str, object], Awaitable[None]]] = None
        
        logger.info(
            "RoomManager initialized",
            max_players=self.config.max_players_per_room,
            room_timeout=self.config.room_timeout,
        )
    
    def set_notify_callback(
        self,
        callback: Callable[[str, object], Awaitable[None]],
    ) -> None:
        """Set callback for sending notifications to clients."""
        self._notify_callback = callback
    
    async def start_cleanup_task(self) -> None:
        """Start the periodic room cleanup task."""
        if self._cleanup_task is None:
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Room cleanup task started")
    
    async def stop_cleanup_task(self) -> None:
        """Stop the periodic room cleanup task."""
        if self._cleanup_task is not None:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            self._cleanup_task = None
            logger.info("Room cleanup task stopped")
    
    async def create_room(
        self,
        client_id: str,
        max_players: Optional[int] = None,
    ) -> RoomOperationResult:
        """
        Create a new room with the client as host.
        
        Args:
            client_id: The client who will be host
            max_players: Optional max player override
            
        Returns:
            RoomOperationResult with room details
        """
        async with self._lock:
            # Check if client is already in a room
            if client_id in self._client_rooms:
                existing_room = self._client_rooms[client_id]
                logger.warning(
                    "Client already in room, cannot create new one",
                    client_id=client_id,
                    existing_room=existing_room,
                )
                return RoomOperationResult(
                    success=False,
                    error=f"Already in room {existing_room}",
                )
            
            # Generate unique room ID
            room_id = self._generate_room_id()
            
            # Create room
            room = Room(
                room_id=room_id,
                host_client_id=client_id,
                max_players=max_players or self.config.max_players_per_room,
            )
            
            # Store room and mapping
            self._rooms[room_id] = room
            self._client_rooms[client_id] = room_id
            
            logger.info(
                "Room created",
                room_id=room_id,
                host_id=client_id,
                max_players=room.max_players,
            )
            
            return RoomOperationResult(
                success=True,
                room_id=room_id,
                room=room,
            )
    
    async def join_room(
        self,
        room_id: str,
        client_id: str,
    ) -> RoomOperationResult:
        """
        Join an existing room as a regular client.
        
        Args:
            room_id: The room to join
            client_id: The client joining
            
        Returns:
            RoomOperationResult with room details
        """
        async with self._lock:
            # Check if client is already in a room
            if client_id in self._client_rooms:
                existing_room = self._client_rooms[client_id]
                if existing_room == room_id:
                    # Already in this room
                    room = self._rooms.get(room_id)
                    return RoomOperationResult(
                        success=True,
                        room_id=room_id,
                        room=room,
                    )
                return RoomOperationResult(
                    success=False,
                    error=f"Already in room {existing_room}",
                )
            
            # Check if room exists
            room = self._rooms.get(room_id)
            if room is None:
                logger.warning(
                    "Room not found",
                    room_id=room_id,
                    client_id=client_id,
                )
                return RoomOperationResult(
                    success=False,
                    error="Room not found",
                )
            
            # Check if room is full
            if room.is_full:
                logger.warning(
                    "Room is full",
                    room_id=room_id,
                    client_id=client_id,
                    player_count=room.player_count,
                )
                return RoomOperationResult(
                    success=False,
                    error="Room is full",
                )
            
            # Add client to room
            room.add_regular_client(client_id)
            self._client_rooms[client_id] = room_id
            
            logger.info(
                "Client joined room",
                room_id=room_id,
                client_id=client_id,
                player_count=room.player_count,
            )
            
            return RoomOperationResult(
                success=True,
                room_id=room_id,
                room=room,
            )
    
    async def leave_room(
        self,
        client_id: str,
        notify_others: bool = True,
    ) -> RoomOperationResult:
        """
        Remove a client from their current room.
        
        If the client is the host, the room is destroyed.
        
        Args:
            client_id: The client leaving
            notify_others: Whether to notify other clients
            
        Returns:
            RoomOperationResult
        """
        async with self._lock:
            room_id = self._client_rooms.get(client_id)
            if room_id is None:
                return RoomOperationResult(
                    success=False,
                    error="Not in any room",
                )
            
            room = self._rooms.get(room_id)
            if room is None:
                # Clean up stale mapping
                del self._client_rooms[client_id]
                return RoomOperationResult(
                    success=False,
                    error="Room no longer exists",
                )
            
            # Check if leaving client is host
            if room.is_host(client_id):
                # Host leaving - destroy room
                return await self._destroy_room_internal(
                    room_id,
                    "Host disconnected",
                    notify_others,
                )
            
            # Regular client leaving
            room.remove_client(client_id)
            del self._client_rooms[client_id]
            
            logger.info(
                "Client left room",
                room_id=room_id,
                client_id=client_id,
                remaining_players=room.player_count,
            )
            
            # Notify other clients
            if notify_others and self._notify_callback:
                notification = PlayerLeftNotification(player_id=client_id)
                for other_client_id in room.all_client_ids:
                    try:
                        await self._notify_callback(other_client_id, notification)
                    except Exception as e:
                        logger.error(
                            "Failed to notify client of player leave",
                            client_id=other_client_id,
                            error=str(e),
                        )
            
            return RoomOperationResult(
                success=True,
                room_id=room_id,
            )
    
    async def destroy_room(
        self,
        room_id: str,
        reason: str = "Room closed",
    ) -> RoomOperationResult:
        """
        Destroy a room and notify all clients.
        
        Args:
            room_id: The room to destroy
            reason: Reason for closure
            
        Returns:
            RoomOperationResult
        """
        async with self._lock:
            return await self._destroy_room_internal(room_id, reason, True)
    
    async def _destroy_room_internal(
        self,
        room_id: str,
        reason: str,
        notify_clients: bool,
    ) -> RoomOperationResult:
        """Internal room destruction (lock must be held)."""
        room = self._rooms.get(room_id)
        if room is None:
            return RoomOperationResult(
                success=False,
                error="Room not found",
            )
        
        # Get all clients before cleanup
        all_clients = list(room.all_client_ids)
        
        # Remove room
        del self._rooms[room_id]
        
        # Clean up client mappings
        for cid in all_clients:
            if cid in self._client_rooms:
                del self._client_rooms[cid]
        
        logger.info(
            "Room destroyed",
            room_id=room_id,
            reason=reason,
            affected_clients=len(all_clients),
        )
        
        # Notify clients
        if notify_clients and self._notify_callback:
            notification = RoomClosedNotification(
                room_id=room_id,
                reason=reason,
            )
            for client_id in all_clients:
                try:
                    await self._notify_callback(client_id, notification)
                except Exception as e:
                    logger.error(
                        "Failed to notify client of room closure",
                        client_id=client_id,
                        error=str(e),
                    )
        
        return RoomOperationResult(
            success=True,
            room_id=room_id,
        )
    
    def get_room(self, room_id: str) -> Optional[Room]:
        """Get a room by ID."""
        return self._rooms.get(room_id)
    
    def get_client_room(self, client_id: str) -> Optional[Room]:
        """Get the room a client is in."""
        room_id = self._client_rooms.get(client_id)
        if room_id:
            return self._rooms.get(room_id)
        return None
    
    def get_client_room_id(self, client_id: str) -> Optional[str]:
        """Get the room ID a client is in."""
        return self._client_rooms.get(client_id)
    
    def get_room_players(self, room_id: str) -> List[PlayerInfo]:
        """Get player info for all players in a room."""
        room = self._rooms.get(room_id)
        if room is None:
            return []
        
        # This returns basic info - caller needs to fill in names from client registry
        players = [
            PlayerInfo(
                client_id=room.host_client_id,
                player_name="",  # Filled by caller
                is_host=True,
            )
        ]
        
        for client_id in room.regular_clients:
            players.append(
                PlayerInfo(
                    client_id=client_id,
                    player_name="",  # Filled by caller
                    is_host=False,
                )
            )
        
        return players
    
    def get_host_id(self, room_id: str) -> Optional[str]:
        """Get the host client ID for a room."""
        room = self._rooms.get(room_id)
        if room:
            return room.host_client_id
        return None
    
    def get_regular_client_ids(self, room_id: str) -> Set[str]:
        """Get regular (non-host) client IDs in a room."""
        room = self._rooms.get(room_id)
        if room:
            return room.regular_clients.copy()
        return set()
    
    def is_host(self, client_id: str, room_id: str) -> bool:
        """Check if a client is the host of a room."""
        room = self._rooms.get(room_id)
        if room:
            return room.is_host(client_id)
        return False
    
    @property
    def room_count(self) -> int:
        """Get total number of active rooms."""
        return len(self._rooms)
    
    @property
    def client_count(self) -> int:
        """Get total number of clients in rooms."""
        return len(self._client_rooms)
    
    def _generate_room_id(self) -> str:
        """Generate a unique room ID."""
        # Use short readable IDs for easier sharing
        while True:
            room_id = uuid.uuid4().hex[:8].upper()
            if room_id not in self._rooms:
                return room_id
    
    async def _cleanup_loop(self) -> None:
        """Periodically clean up stale rooms."""
        while True:
            try:
                await asyncio.sleep(60)  # Check every minute
                await self._cleanup_stale_rooms()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in cleanup loop", error=str(e))
    
    async def _cleanup_stale_rooms(self) -> None:
        """Remove rooms that have been inactive too long."""
        async with self._lock:
            stale_rooms = [
                room_id
                for room_id, room in self._rooms.items()
                if room.is_stale(self.config.room_timeout)
            ]
            
            for room_id in stale_rooms:
                logger.info(
                    "Cleaning up stale room",
                    room_id=room_id,
                )
                await self._destroy_room_internal(
                    room_id,
                    "Room timed out due to inactivity",
                    True,
                )
