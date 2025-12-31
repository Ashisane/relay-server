"""Packet definitions and serialization matching the relay server protocol."""

import time
from enum import IntEnum
from typing import Dict, Any, Optional, List
import msgpack


class PacketType(IntEnum):
    """Packet type identifiers matching relay server."""
    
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
    UDP_REGISTER = 102


def serialize_packet(packet: Dict[str, Any]) -> bytes:
    """Serialize a packet to MessagePack bytes."""
    return msgpack.packb(packet, use_bin_type=True)


def deserialize_packet(data: bytes) -> Dict[str, Any]:
    """Deserialize MessagePack bytes to a packet dict."""
    return msgpack.unpackb(data, raw=False)


# =============================================================================
# TCP Packet Builders
# =============================================================================

def create_room_request(client_id: str, player_name: str) -> Dict[str, Any]:
    """Create a room creation request packet."""
    return {
        "packet_type": PacketType.CREATE_ROOM_REQUEST,
        "client_id": client_id,
        "player_name": player_name,
        "timestamp": time.time(),
    }


def join_room_request(room_id: str, client_id: str, player_name: str) -> Dict[str, Any]:
    """Create a room join request packet."""
    return {
        "packet_type": PacketType.JOIN_ROOM_REQUEST,
        "room_id": room_id,
        "client_id": client_id,
        "player_name": player_name,
        "timestamp": time.time(),
    }


def leave_room_request(room_id: str, client_id: str) -> Dict[str, Any]:
    """Create a room leave request packet."""
    return {
        "packet_type": PacketType.LEAVE_ROOM_REQUEST,
        "room_id": room_id,
        "client_id": client_id,
        "timestamp": time.time(),
    }


def heartbeat_packet(client_id: Optional[str] = None) -> Dict[str, Any]:
    """Create a heartbeat packet."""
    return {
        "packet_type": PacketType.HEARTBEAT,
        "client_id": client_id,
        "timestamp": time.time(),
    }


def heartbeat_response_packet() -> Dict[str, Any]:
    """Create a heartbeat response packet."""
    return {
        "packet_type": PacketType.HEARTBEAT_RESPONSE,
        "timestamp": time.time(),
    }


# =============================================================================
# UDP Packet Builders
# =============================================================================

def udp_register_packet(client_id: str, room_id: str, seq_num: int) -> Dict[str, Any]:
    """Create a UDP registration packet."""
    return {
        "packet_type": PacketType.UDP_REGISTER,
        "client_id": client_id,
        "room_id": room_id,
        "seq_num": seq_num,
        "timestamp": time.time(),
    }


def input_packet(
    client_id: str,
    room_id: str,
    tick: int,
    seq_num: int,
    inputs: Dict[str, Any],
) -> Dict[str, Any]:
    """Create an input packet (REGULAR client -> HOST)."""
    return {
        "packet_type": PacketType.INPUT_PACKET,
        "client_id": client_id,
        "room_id": room_id,
        "tick": tick,
        "seq_num": seq_num,
        "inputs": inputs,
        "timestamp": time.time(),
    }


def state_snapshot(
    room_id: str,
    tick: int,
    seq_num: int,
    players: List[Dict[str, Any]],
    ball: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Create a state snapshot packet (HOST -> REGULAR clients)."""
    return {
        "packet_type": PacketType.STATE_SNAPSHOT,
        "room_id": room_id,
        "tick": tick,
        "seq_num": seq_num,
        "players": players,
        "ball": ball,
        "score_home": 0,
        "score_away": 0,
        "game_time": 0.0,
        "timestamp": time.time(),
    }


def player_state(
    client_id: str,
    x: float,
    y: float,
    vx: float = 0.0,
    vy: float = 0.0,
) -> Dict[str, Any]:
    """Create a player state for inclusion in snapshots."""
    return {
        "client_id": client_id,
        "position_x": x,
        "position_y": y,
        "position_z": 0.0,
        "velocity_x": vx,
        "velocity_y": vy,
        "velocity_z": 0.0,
        "rotation": 0.0,
    }
