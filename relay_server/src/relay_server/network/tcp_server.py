"""TCP server for room management and control messages."""

import asyncio
import struct
from typing import Dict, Optional, Callable, Awaitable
import msgpack
import structlog

from relay_server.models.client import ConnectedClient
from relay_server.models.packets import (
    PacketType,
    CreateRoomRequest,
    CreateRoomResponse,
    JoinRoomRequest,
    JoinRoomResponse,
    LeaveRoomRequest,
    HeartbeatPacket,
    HeartbeatResponsePacket,
    PlayerJoinedNotification,
    PlayerInfo,
    get_tcp_packet_class,
)
from relay_server.room_manager import RoomManager
from relay_server.heartbeat import HeartbeatManager
from relay_server.metrics import get_metrics
from relay_server.config import get_config


logger = structlog.get_logger(__name__)


# Message framing: 4-byte length prefix (big-endian) + msgpack data
HEADER_SIZE = 4
MAX_MESSAGE_SIZE = 65536


class TCPProtocol(asyncio.Protocol):
    """
    asyncio Protocol for handling TCP connections.
    
    Uses length-prefixed framing: [4-byte length][msgpack payload]
    """
    
    def __init__(self, server: "TCPServer"):
        self.server = server
        self.transport: Optional[asyncio.Transport] = None
        self.client: Optional[ConnectedClient] = None
        self.buffer = b""
        
    def connection_made(self, transport: asyncio.Transport) -> None:
        """Called when a connection is established."""
        self.transport = transport
        peername = transport.get_extra_info("peername")
        
        logger.info(
            "TCP connection established",
            peer=peername,
        )
        
        metrics = get_metrics()
        metrics.tcp_connections_total += 1
        metrics.tcp_connections_active += 1
    
    def connection_lost(self, exc: Optional[Exception]) -> None:
        """Called when the connection is lost."""
        if self.client:
            logger.info(
                "TCP connection lost",
                client_id=self.client.client_id,
                error=str(exc) if exc else None,
            )
            # Handle disconnection asynchronously
            asyncio.create_task(
                self.server.handle_disconnect(self.client.client_id)
            )
        else:
            logger.debug("Unauthenticated TCP connection closed")
        
        metrics = get_metrics()
        metrics.tcp_connections_active -= 1
    
    def data_received(self, data: bytes) -> None:
        """Called when data is received."""
        self.buffer += data
        
        metrics = get_metrics()
        metrics.tcp_bytes_received += len(data)
        
        # Process all complete messages in buffer
        while len(self.buffer) >= HEADER_SIZE:
            # Read length prefix
            msg_length = struct.unpack(">I", self.buffer[:HEADER_SIZE])[0]
            
            if msg_length > MAX_MESSAGE_SIZE:
                logger.error(
                    "Message too large",
                    length=msg_length,
                    max=MAX_MESSAGE_SIZE,
                )
                self.transport.close()
                return
            
            # Check if we have the full message
            total_length = HEADER_SIZE + msg_length
            if len(self.buffer) < total_length:
                break
            
            # Extract message
            msg_data = self.buffer[HEADER_SIZE:total_length]
            self.buffer = self.buffer[total_length:]
            
            metrics.tcp_packets_received += 1
            
            # Process message asynchronously
            asyncio.create_task(self._process_message(msg_data))
    
    async def _process_message(self, data: bytes) -> None:
        """Process a complete message."""
        try:
            # Decode msgpack
            msg_dict = msgpack.unpackb(data, raw=False)
            
            if "packet_type" not in msg_dict:
                logger.warning("Message missing packet_type")
                return
            
            packet_type = msg_dict["packet_type"]
            
            # Route to handler
            await self.server.handle_packet(
                self,
                packet_type,
                msg_dict,
            )
            
        except msgpack.UnpackException as e:
            logger.error("Failed to decode msgpack", error=str(e))
        except Exception as e:
            logger.error("Error processing message", error=str(e))
    
    def send_packet(self, packet) -> None:
        """Send a packet to this client."""
        if self.transport is None or self.transport.is_closing():
            return
        
        try:
            # Serialize to msgpack
            data = msgpack.packb(packet.model_dump(), use_bin_type=True)
            
            # Add length prefix
            header = struct.pack(">I", len(data))
            self.transport.write(header + data)
            
            metrics = get_metrics()
            metrics.tcp_packets_sent += 1
            metrics.tcp_bytes_sent += len(header) + len(data)
            
        except Exception as e:
            logger.error(
                "Error sending packet",
                client_id=self.client.client_id if self.client else None,
                error=str(e),
            )


class TCPServer:
    """
    TCP server for handling room management and control messages.
    
    Manages client connections, room operations, and heartbeat.
    """
    
    def __init__(
        self,
        room_manager: RoomManager,
        heartbeat_manager: HeartbeatManager,
    ):
        self.config = get_config()
        self.room_manager = room_manager
        self.heartbeat_manager = heartbeat_manager
        
        # Client registry: client_id -> ConnectedClient
        self._clients: Dict[str, ConnectedClient] = {}
        
        # Protocol registry: client_id -> TCPProtocol
        self._protocols: Dict[str, TCPProtocol] = {}
        
        # Server instance
        self._server: Optional[asyncio.AbstractServer] = None
        
        # Set up room manager callback
        self.room_manager.set_notify_callback(self._notify_client)
        
        # Set up heartbeat callbacks
        self.heartbeat_manager.set_callbacks(
            send_callback=self._send_heartbeat,
            timeout_callback=self._handle_heartbeat_timeout,
        )
        
        logger.info(
            "TCPServer initialized",
            port=self.config.tcp_port,
        )
    
    async def start(self) -> None:
        """Start the TCP server."""
        loop = asyncio.get_event_loop()
        
        self._server = await loop.create_server(
            lambda: TCPProtocol(self),
            self.config.bind_address,
            self.config.tcp_port,
        )
        
        logger.info(
            "TCP server started",
            address=self.config.bind_address,
            port=self.config.tcp_port,
        )
    
    async def stop(self) -> None:
        """Stop the TCP server."""
        if self._server:
            self._server.close()
            await self._server.wait_closed()
            logger.info("TCP server stopped")
        
        # Close all client connections
        for client_id in list(self._protocols.keys()):
            await self.handle_disconnect(client_id)
    
    async def handle_packet(
        self,
        protocol: TCPProtocol,
        packet_type: int,
        data: dict,
    ) -> None:
        """Handle an incoming packet."""
        handlers = {
            PacketType.CREATE_ROOM_REQUEST: self._handle_create_room,
            PacketType.JOIN_ROOM_REQUEST: self._handle_join_room,
            PacketType.LEAVE_ROOM_REQUEST: self._handle_leave_room,
            PacketType.HEARTBEAT: self._handle_heartbeat,
            PacketType.HEARTBEAT_RESPONSE: self._handle_heartbeat_response,
        }
        
        handler = handlers.get(packet_type)
        if handler:
            await handler(protocol, data)
        else:
            logger.warning(
                "Unknown packet type",
                packet_type=packet_type,
            )
    
    async def _handle_create_room(
        self,
        protocol: TCPProtocol,
        data: dict,
    ) -> None:
        """Handle room creation request."""
        try:
            request = CreateRoomRequest.model_validate(data)
        except Exception as e:
            logger.warning("Invalid create room request", error=str(e))
            protocol.send_packet(CreateRoomResponse(
                success=False,
                error="Invalid request format",
            ))
            return
        
        # Create or get client
        client = self._get_or_create_client(
            protocol,
            request.client_id,
            request.player_name,
        )
        
        # Create room
        result = await self.room_manager.create_room(request.client_id)
        
        if result.success:
            client.is_host = True
            client.room_id = result.room_id
            
            metrics = get_metrics()
            metrics.rooms_created_total += 1
            metrics.rooms_active = self.room_manager.room_count
            
            logger.info(
                "Room created",
                room_id=result.room_id,
                client_id=request.client_id,
            )
        
        protocol.send_packet(CreateRoomResponse(
            success=result.success,
            room_id=result.room_id,
            error=result.error,
        ))
    
    async def _handle_join_room(
        self,
        protocol: TCPProtocol,
        data: dict,
    ) -> None:
        """Handle room join request."""
        try:
            request = JoinRoomRequest.model_validate(data)
        except Exception as e:
            logger.warning("Invalid join room request", error=str(e))
            protocol.send_packet(JoinRoomResponse(
                success=False,
                error="Invalid request format",
            ))
            return
        
        # Create or get client
        client = self._get_or_create_client(
            protocol,
            request.client_id,
            request.player_name,
        )
        
        # Join room
        result = await self.room_manager.join_room(
            request.room_id,
            request.client_id,
        )
        
        if result.success:
            client.room_id = request.room_id
            client.is_host = False
            
            # Get player list
            players = []
            room = result.room
            if room:
                # Add host
                host = self._clients.get(room.host_client_id)
                if host:
                    players.append(PlayerInfo(
                        client_id=room.host_client_id,
                        player_name=host.player_name,
                        is_host=True,
                    ))
                
                # Add regular clients
                for cid in room.regular_clients:
                    c = self._clients.get(cid)
                    if c:
                        players.append(PlayerInfo(
                            client_id=cid,
                            player_name=c.player_name,
                            is_host=False,
                        ))
            
            # Notify other clients in room
            notification = PlayerJoinedNotification(
                player_id=request.client_id,
                player_name=request.player_name,
            )
            if room:
                for other_client_id in room.all_client_ids:
                    if other_client_id != request.client_id:
                        await self._notify_client(other_client_id, notification)
            
            logger.info(
                "Client joined room",
                room_id=request.room_id,
                client_id=request.client_id,
            )
            
            protocol.send_packet(JoinRoomResponse(
                success=True,
                is_host=False,
                players=players,
            ))
        else:
            protocol.send_packet(JoinRoomResponse(
                success=False,
                error=result.error,
            ))
    
    async def _handle_leave_room(
        self,
        protocol: TCPProtocol,
        data: dict,
    ) -> None:
        """Handle room leave request."""
        try:
            request = LeaveRoomRequest.model_validate(data)
        except Exception as e:
            logger.warning("Invalid leave room request", error=str(e))
            return
        
        client = self._clients.get(request.client_id)
        if client:
            client.room_id = None
            client.is_host = False
        
        await self.room_manager.leave_room(request.client_id)
        
        metrics = get_metrics()
        metrics.rooms_active = self.room_manager.room_count
        
        logger.info(
            "Client left room",
            room_id=request.room_id,
            client_id=request.client_id,
        )
    
    async def _handle_heartbeat(
        self,
        protocol: TCPProtocol,
        data: dict,
    ) -> None:
        """Handle heartbeat from client."""
        try:
            request = HeartbeatPacket.model_validate(data)
        except Exception as e:
            logger.warning("Invalid heartbeat", error=str(e))
            return
        
        # Update client heartbeat
        if protocol.client:
            protocol.client.update_heartbeat()
        
        # Send response
        protocol.send_packet(HeartbeatResponsePacket())
    
    async def _handle_heartbeat_response(
        self,
        protocol: TCPProtocol,
        data: dict,
    ) -> None:
        """Handle heartbeat response from client."""
        if protocol.client:
            self.heartbeat_manager.record_response(protocol.client.client_id)
            protocol.client.update_heartbeat()
    
    async def handle_disconnect(self, client_id: str) -> None:
        """Handle client disconnection."""
        client = self._clients.pop(client_id, None)
        protocol = self._protocols.pop(client_id, None)
        
        if client:
            # Unregister from heartbeat
            self.heartbeat_manager.unregister_client(client_id)
            
            # Leave room
            await self.room_manager.leave_room(client_id)
            
            logger.info(
                "Client disconnected and cleaned up",
                client_id=client_id,
            )
            
            metrics = get_metrics()
            metrics.rooms_active = self.room_manager.room_count
    
    def _get_or_create_client(
        self,
        protocol: TCPProtocol,
        client_id: str,
        player_name: str,
    ) -> ConnectedClient:
        """Get existing client or create new one."""
        if client_id in self._clients:
            client = self._clients[client_id]
            # Update transport if reconnecting
            client.tcp_transport = protocol.transport
            protocol.client = client
            self._protocols[client_id] = protocol
            return client
        
        # Create new client
        client = ConnectedClient(
            client_id=client_id,
            player_name=player_name,
            tcp_transport=protocol.transport,
        )
        
        self._clients[client_id] = client
        self._protocols[client_id] = protocol
        protocol.client = client
        
        # Register for heartbeat
        self.heartbeat_manager.register_client(client_id)
        
        logger.info(
            "New client registered",
            client_id=client_id,
            player_name=player_name,
        )
        
        return client
    
    async def _notify_client(self, client_id: str, packet) -> None:
        """Send a notification packet to a client."""
        protocol = self._protocols.get(client_id)
        if protocol:
            protocol.send_packet(packet)
    
    async def _send_heartbeat(
        self,
        client_id: str,
        heartbeat: HeartbeatPacket,
    ) -> None:
        """Send heartbeat to a client."""
        await self._notify_client(client_id, heartbeat)
    
    async def _handle_heartbeat_timeout(self, client_id: str) -> None:
        """Handle heartbeat timeout for a client."""
        logger.warning(
            "Client heartbeat timeout, disconnecting",
            client_id=client_id,
        )
        await self.handle_disconnect(client_id)
    
    def get_client(self, client_id: str) -> Optional[ConnectedClient]:
        """Get a client by ID."""
        return self._clients.get(client_id)
    
    def get_all_clients(self) -> Dict[str, ConnectedClient]:
        """Get all connected clients."""
        return self._clients.copy()
