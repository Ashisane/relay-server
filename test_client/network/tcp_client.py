"""TCP client for room management and control messages."""

import asyncio
import struct
from typing import Optional, Callable, Dict, Any, List
import time

from network.packets import (
    PacketType,
    serialize_packet,
    deserialize_packet,
    create_room_request,
    join_room_request,
    leave_room_request,
    heartbeat_response_packet,
)
from config import SERVER_HOST, TCP_PORT, HEARTBEAT_INTERVAL


# Message framing: 4-byte length prefix (big-endian) + msgpack data
HEADER_SIZE = 4


class TCPClient:
    """
    TCP client for room management communication with relay server.
    
    Handles room creation, joining, leaving, and control messages.
    """
    
    def __init__(self):
        self.host = SERVER_HOST
        self.port = TCP_PORT
        
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        
        self.connected = False
        self.client_id: Optional[str] = None
        self.player_name: Optional[str] = None
        self.room_id: Optional[str] = None
        self.is_host = False
        
        # Callbacks
        self.on_connected: Optional[Callable[[], None]] = None
        self.on_disconnected: Optional[Callable[[str], None]] = None
        self.on_room_created: Optional[Callable[[str], None]] = None
        self.on_room_joined: Optional[Callable[[str, bool, List[Dict]], None]] = None
        self.on_room_closed: Optional[Callable[[str], None]] = None
        self.on_player_joined: Optional[Callable[[str, str], None]] = None
        self.on_player_left: Optional[Callable[[str], None]] = None
        self.on_error: Optional[Callable[[str], None]] = None
        
        # Receive task
        self._receive_task: Optional[asyncio.Task] = None
        self._heartbeat_task: Optional[asyncio.Task] = None
        
        # Metrics
        self.packets_sent = 0
        self.packets_received = 0
        self.last_heartbeat = 0.0
    
    async def connect(self, client_id: str, player_name: str) -> bool:
        """
        Connect to the relay server.
        
        Args:
            client_id: Unique client identifier
            player_name: Display name for the player
            
        Returns:
            True if connection successful
        """
        self.client_id = client_id
        self.player_name = player_name
        
        try:
            self.reader, self.writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=5.0,
            )
            self.connected = True
            self.last_heartbeat = time.time()
            
            # Start receive loop
            self._receive_task = asyncio.create_task(self._receive_loop())
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            
            if self.on_connected:
                self.on_connected()
            
            return True
            
        except asyncio.TimeoutError:
            if self.on_error:
                self.on_error("Connection timeout")
            return False
        except Exception as e:
            if self.on_error:
                self.on_error(f"Connection failed: {e}")
            return False
    
    async def disconnect(self) -> None:
        """Disconnect from the server."""
        self.connected = False
        
        # Cancel tasks
        if self._receive_task:
            self._receive_task.cancel()
            try:
                await self._receive_task
            except asyncio.CancelledError:
                pass
        
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
        
        # Close connection
        if self.writer:
            self.writer.close()
            try:
                await self.writer.wait_closed()
            except Exception:
                pass
        
        self.reader = None
        self.writer = None
        self.room_id = None
        self.is_host = False
    
    async def create_room(self) -> None:
        """Send a create room request."""
        if not self.connected or not self.client_id:
            return
        
        packet = create_room_request(self.client_id, self.player_name or "Player")
        await self._send_packet(packet)
    
    async def join_room(self, room_id: str) -> None:
        """Send a join room request."""
        if not self.connected or not self.client_id:
            return
        
        packet = join_room_request(room_id, self.client_id, self.player_name or "Player")
        await self._send_packet(packet)
    
    async def leave_room(self) -> None:
        """Send a leave room request."""
        if not self.connected or not self.client_id or not self.room_id:
            return
        
        packet = leave_room_request(self.room_id, self.client_id)
        await self._send_packet(packet)
        
        self.room_id = None
        self.is_host = False
    
    async def _send_packet(self, packet: Dict[str, Any]) -> None:
        """Send a packet with length prefix."""
        if not self.writer:
            return
        
        try:
            data = serialize_packet(packet)
            header = struct.pack(">I", len(data))
            self.writer.write(header + data)
            await self.writer.drain()
            self.packets_sent += 1
        except Exception as e:
            print(f"TCP send error: {e}")
            await self._handle_disconnect("Send error")
    
    async def _receive_loop(self) -> None:
        """Receive and process incoming packets."""
        buffer = b""
        
        while self.connected and self.reader:
            try:
                # Read data
                data = await self.reader.read(4096)
                if not data:
                    await self._handle_disconnect("Connection closed")
                    break
                
                buffer += data
                
                # Process complete messages
                while len(buffer) >= HEADER_SIZE:
                    msg_length = struct.unpack(">I", buffer[:HEADER_SIZE])[0]
                    total_length = HEADER_SIZE + msg_length
                    
                    if len(buffer) < total_length:
                        break
                    
                    # Extract and process message
                    msg_data = buffer[HEADER_SIZE:total_length]
                    buffer = buffer[total_length:]
                    
                    try:
                        packet = deserialize_packet(msg_data)
                        self.packets_received += 1
                        await self._handle_packet(packet)
                    except Exception as e:
                        print(f"Packet parse error: {e}")
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"TCP receive error: {e}")
                await self._handle_disconnect(str(e))
                break
    
    async def _handle_packet(self, packet: Dict[str, Any]) -> None:
        """Handle a received packet."""
        packet_type = packet.get("packet_type")
        
        if packet_type == PacketType.CREATE_ROOM_RESPONSE:
            if packet.get("success"):
                self.room_id = packet.get("room_id")
                self.is_host = True
                if self.on_room_created:
                    self.on_room_created(self.room_id)
            else:
                if self.on_error:
                    self.on_error(packet.get("error", "Failed to create room"))
        
        elif packet_type == PacketType.JOIN_ROOM_RESPONSE:
            if packet.get("success"):
                # Room ID should already be set from the request
                self.is_host = packet.get("is_host", False)
                players = packet.get("players", [])
                if self.on_room_joined:
                    self.on_room_joined(self.room_id, self.is_host, players)
            else:
                if self.on_error:
                    self.on_error(packet.get("error", "Failed to join room"))
        
        elif packet_type == PacketType.ROOM_CLOSED:
            room_id = packet.get("room_id")
            reason = packet.get("reason", "Room closed")
            self.room_id = None
            self.is_host = False
            if self.on_room_closed:
                self.on_room_closed(reason)
        
        elif packet_type == PacketType.PLAYER_JOINED:
            player_id = packet.get("player_id")
            player_name = packet.get("player_name")
            if self.on_player_joined:
                self.on_player_joined(player_id, player_name)
        
        elif packet_type == PacketType.PLAYER_LEFT:
            player_id = packet.get("player_id")
            if self.on_player_left:
                self.on_player_left(player_id)
        
        elif packet_type == PacketType.HEARTBEAT:
            # Respond to server heartbeat
            response = heartbeat_response_packet()
            await self._send_packet(response)
            self.last_heartbeat = time.time()
        
        elif packet_type == PacketType.HEARTBEAT_RESPONSE:
            self.last_heartbeat = time.time()
        
        elif packet_type == PacketType.ERROR:
            if self.on_error:
                self.on_error(packet.get("error_message", "Unknown error"))
    
    async def _heartbeat_loop(self) -> None:
        """Send periodic heartbeats."""
        while self.connected:
            try:
                await asyncio.sleep(HEARTBEAT_INTERVAL)
                # Heartbeat is handled by server, we just respond
            except asyncio.CancelledError:
                break
    
    async def _handle_disconnect(self, reason: str) -> None:
        """Handle disconnection."""
        if self.connected:
            self.connected = False
            self.room_id = None
            self.is_host = False
            if self.on_disconnected:
                self.on_disconnected(reason)
