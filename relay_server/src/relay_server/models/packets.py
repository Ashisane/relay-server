"""Packet definitions for TCP and UDP communication."""

from enum import IntEnum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator
import time


class PacketType(IntEnum):
    """Packet type identifiers for network messages."""
    
    # TCP Control Messages (1-99)
    CREATE_ROOM_REQUEST = 1
    CREATE_ROOM_RESPONSE = 2
    JOIN_ROOM_REQUEST = 3
    JOIN_ROOM_RESPONSE = 4
    LEAVE_ROOM_REQUEST = 5
    ROOM_CLOSED = 6
    PLAYER_JOINED = 7
    PLAYER_LEFT = 8
    HEARTBEAT = 9
    HEARTBEAT_RESPONSE = 10
    ERROR = 11
    
    # UDP Game Data (100-199)
    INPUT_PACKET = 100
    STATE_SNAPSHOT = 101
    UDP_REGISTER = 102  # First packet to associate UDP addr with client


# =============================================================================
# Base Classes
# =============================================================================

class TCPPacket(BaseModel):
    """Base class for all TCP packets."""
    
    packet_type: int
    timestamp: float = Field(default_factory=time.time)
    
    class Config:
        extra = "forbid"


class UDPPacket(BaseModel):
    """Base class for all UDP packets."""
    
    packet_type: int
    seq_num: int = Field(ge=0, description="Sequence number for ordering/dedup")
    timestamp: float = Field(default_factory=time.time)
    
    class Config:
        extra = "forbid"


# =============================================================================
# TCP Packets - Room Management
# =============================================================================

class CreateRoomRequest(TCPPacket):
    """Request from client to create a new room and become host."""
    
    packet_type: int = PacketType.CREATE_ROOM_REQUEST
    client_id: str = Field(min_length=1, max_length=64)
    player_name: str = Field(min_length=1, max_length=32)


class CreateRoomResponse(TCPPacket):
    """Response to room creation request."""
    
    packet_type: int = PacketType.CREATE_ROOM_RESPONSE
    success: bool
    room_id: Optional[str] = None
    error: Optional[str] = None


class JoinRoomRequest(TCPPacket):
    """Request from client to join an existing room."""
    
    packet_type: int = PacketType.JOIN_ROOM_REQUEST
    room_id: str = Field(min_length=1, max_length=64)
    client_id: str = Field(min_length=1, max_length=64)
    player_name: str = Field(min_length=1, max_length=32)


class PlayerInfo(BaseModel):
    """Information about a player in a room."""
    
    client_id: str
    player_name: str
    is_host: bool


class JoinRoomResponse(TCPPacket):
    """Response to room join request."""
    
    packet_type: int = PacketType.JOIN_ROOM_RESPONSE
    success: bool
    is_host: bool = False
    players: List[PlayerInfo] = Field(default_factory=list)
    error: Optional[str] = None


class LeaveRoomRequest(TCPPacket):
    """Request from client to leave current room."""
    
    packet_type: int = PacketType.LEAVE_ROOM_REQUEST
    room_id: str
    client_id: str


class RoomClosedNotification(TCPPacket):
    """Notification that a room has been closed."""
    
    packet_type: int = PacketType.ROOM_CLOSED
    room_id: str
    reason: str = "Host disconnected"


class PlayerJoinedNotification(TCPPacket):
    """Notification that a player joined the room."""
    
    packet_type: int = PacketType.PLAYER_JOINED
    player_id: str
    player_name: str


class PlayerLeftNotification(TCPPacket):
    """Notification that a player left the room."""
    
    packet_type: int = PacketType.PLAYER_LEFT
    player_id: str


class HeartbeatPacket(TCPPacket):
    """Heartbeat for connection health monitoring."""
    
    packet_type: int = PacketType.HEARTBEAT
    client_id: Optional[str] = None


class HeartbeatResponsePacket(TCPPacket):
    """Response to heartbeat."""
    
    packet_type: int = PacketType.HEARTBEAT_RESPONSE


class ErrorPacket(TCPPacket):
    """Generic error packet."""
    
    packet_type: int = PacketType.ERROR
    error_code: int
    error_message: str


# =============================================================================
# UDP Packets - Game Data
# =============================================================================

class UDPRegisterPacket(UDPPacket):
    """First UDP packet to associate UDP address with client."""
    
    packet_type: int = PacketType.UDP_REGISTER
    client_id: str = Field(min_length=1, max_length=64)
    room_id: str = Field(min_length=1, max_length=64)


class InputPacket(UDPPacket):
    """Input packet from REGULAR client to HOST via relay."""
    
    packet_type: int = PacketType.INPUT_PACKET
    tick: int = Field(ge=0, description="Game tick/frame number")
    client_id: str = Field(min_length=1, max_length=64)
    room_id: str = Field(min_length=1, max_length=64)
    
    # Input data - flexible dict to support various input types
    inputs: Dict[str, Any] = Field(default_factory=dict)
    
    @field_validator("inputs")
    @classmethod
    def validate_inputs_size(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure inputs dict isn't unreasonably large."""
        if len(str(v)) > 4096:
            raise ValueError("Input data too large (max 4KB)")
        return v


class PlayerState(BaseModel):
    """State of a single player in the game."""
    
    client_id: str
    position_x: float
    position_y: float
    position_z: float = 0.0
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    velocity_z: float = 0.0
    rotation: float = 0.0
    # Ragdoll-specific state
    animation_state: Optional[str] = None
    extra_data: Optional[Dict[str, Any]] = None


class BallState(BaseModel):
    """State of the ball in the game."""
    
    position_x: float
    position_y: float
    position_z: float = 0.0
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    velocity_z: float = 0.0
    rotation_x: float = 0.0
    rotation_y: float = 0.0
    rotation_z: float = 0.0


class StateSnapshot(UDPPacket):
    """State snapshot from HOST to all REGULAR clients via relay."""
    
    packet_type: int = PacketType.STATE_SNAPSHOT
    tick: int = Field(ge=0, description="Game tick/frame number")
    room_id: str = Field(min_length=1, max_length=64)
    
    # Game state
    players: List[PlayerState] = Field(default_factory=list)
    ball: Optional[BallState] = None
    
    # Score/game state
    score_home: int = 0
    score_away: int = 0
    game_time: float = 0.0
    
    # Additional game data
    extra_data: Optional[Dict[str, Any]] = None


# =============================================================================
# Packet Parsing Helpers
# =============================================================================

def get_tcp_packet_class(packet_type: int) -> Optional[type]:
    """Get the packet class for a TCP packet type."""
    mapping = {
        PacketType.CREATE_ROOM_REQUEST: CreateRoomRequest,
        PacketType.CREATE_ROOM_RESPONSE: CreateRoomResponse,
        PacketType.JOIN_ROOM_REQUEST: JoinRoomRequest,
        PacketType.JOIN_ROOM_RESPONSE: JoinRoomResponse,
        PacketType.LEAVE_ROOM_REQUEST: LeaveRoomRequest,
        PacketType.ROOM_CLOSED: RoomClosedNotification,
        PacketType.PLAYER_JOINED: PlayerJoinedNotification,
        PacketType.PLAYER_LEFT: PlayerLeftNotification,
        PacketType.HEARTBEAT: HeartbeatPacket,
        PacketType.HEARTBEAT_RESPONSE: HeartbeatResponsePacket,
        PacketType.ERROR: ErrorPacket,
    }
    return mapping.get(packet_type)


def get_udp_packet_class(packet_type: int) -> Optional[type]:
    """Get the packet class for a UDP packet type."""
    mapping = {
        PacketType.UDP_REGISTER: UDPRegisterPacket,
        PacketType.INPUT_PACKET: InputPacket,
        PacketType.STATE_SNAPSHOT: StateSnapshot,
    }
    return mapping.get(packet_type)
