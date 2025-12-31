"""UDP server for game data transmission."""

import asyncio
from typing import Dict, Optional, Tuple
import msgpack
import structlog

from relay_server.models.client import ConnectedClient
from relay_server.models.packets import (
    PacketType,
    UDPRegisterPacket,
    InputPacket,
    StateSnapshot,
    get_udp_packet_class,
)
from relay_server.room_manager import RoomManager
from relay_server.validation.packet_validator import PacketValidator
from relay_server.validation.state_validator import StateValidator
from relay_server.metrics import get_metrics
from relay_server.config import get_config


logger = structlog.get_logger(__name__)


class UDPProtocol(asyncio.DatagramProtocol):
    """
    asyncio Protocol for handling UDP datagrams.
    
    Routes input packets from REGULAR clients to HOST,
    and broadcasts state snapshots from HOST to REGULAR clients.
    """
    
    def __init__(self, server: "UDPServer"):
        self.server = server
        self.transport: Optional[asyncio.DatagramTransport] = None
    
    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        """Called when the endpoint is ready."""
        self.transport = transport
        logger.info("UDP server ready")
    
    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Called when a datagram is received."""
        metrics = get_metrics()
        metrics.udp_bytes_received += len(data)
        metrics.udp_packets_received += 1
        
        # Process asynchronously
        asyncio.create_task(self._process_datagram(data, addr))
    
    def error_received(self, exc: Exception) -> None:
        """Called when an error occurs."""
        logger.error("UDP error", error=str(exc))
    
    async def _process_datagram(
        self,
        data: bytes,
        addr: Tuple[str, int],
    ) -> None:
        """Process a received datagram."""
        try:
            await self.server.handle_datagram(data, addr)
        except Exception as e:
            logger.error(
                "Error processing UDP datagram",
                addr=addr,
                error=str(e),
            )
    
    def send_to(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Send data to an address."""
        if self.transport:
            self.transport.sendto(data, addr)
            
            metrics = get_metrics()
            metrics.udp_bytes_sent += len(data)
            metrics.udp_packets_sent += 1


class UDPServer:
    """
    UDP server for game data relay.
    
    Handles:
    - UDP address registration (associating UDP addr with TCP client)
    - Input packet forwarding (REGULAR → HOST)
    - State snapshot broadcasting (HOST → all REGULAR clients)
    """
    
    def __init__(
        self,
        room_manager: RoomManager,
        get_client_callback,
    ):
        self.config = get_config()
        self.room_manager = room_manager
        self._get_client = get_client_callback
        
        # UDP address to client mapping
        self._addr_to_client: Dict[Tuple[str, int], str] = {}
        self._client_to_addr: Dict[str, Tuple[str, int]] = {}
        
        # Validators
        self.packet_validator = PacketValidator()
        self.state_validator = StateValidator()
        
        # Protocol instance
        self._protocol: Optional[UDPProtocol] = None
        self._transport: Optional[asyncio.DatagramTransport] = None
        
        logger.info(
            "UDPServer initialized",
            port=self.config.udp_port,
        )
    
    async def start(self) -> None:
        """Start the UDP server."""
        loop = asyncio.get_event_loop()
        
        self._transport, self._protocol = await loop.create_datagram_endpoint(
            lambda: UDPProtocol(self),
            local_addr=(self.config.bind_address, self.config.udp_port),
        )
        
        logger.info(
            "UDP server started",
            address=self.config.bind_address,
            port=self.config.udp_port,
        )
    
    async def stop(self) -> None:
        """Stop the UDP server."""
        if self._transport:
            self._transport.close()
            logger.info("UDP server stopped")
    
    async def handle_datagram(
        self,
        data: bytes,
        addr: Tuple[str, int],
    ) -> None:
        """Handle an incoming UDP datagram."""
        # Validate size
        result = self.packet_validator.validate_size(data)
        if not result.is_valid:
            metrics = get_metrics()
            metrics.packets_dropped_invalid += 1
            return
        
        try:
            # Decode msgpack
            msg_dict = msgpack.unpackb(data, raw=False)
            
            if "packet_type" not in msg_dict:
                logger.warning("UDP packet missing packet_type", addr=addr)
                return
            
            packet_type = msg_dict["packet_type"]
            
            # Route by packet type
            if packet_type == PacketType.UDP_REGISTER:
                await self._handle_register(msg_dict, addr)
            elif packet_type == PacketType.INPUT_PACKET:
                await self._handle_input(msg_dict, addr, data)
            elif packet_type == PacketType.STATE_SNAPSHOT:
                await self._handle_snapshot(msg_dict, addr, data)
            else:
                logger.warning(
                    "Unknown UDP packet type",
                    packet_type=packet_type,
                    addr=addr,
                )
        
        except msgpack.UnpackException as e:
            logger.warning("Failed to decode UDP msgpack", error=str(e))
            metrics = get_metrics()
            metrics.packets_dropped_invalid += 1
        except Exception as e:
            logger.error("Error handling UDP datagram", error=str(e))
    
    async def _handle_register(
        self,
        data: dict,
        addr: Tuple[str, int],
    ) -> None:
        """Handle UDP registration packet."""
        try:
            packet = UDPRegisterPacket.model_validate(data)
        except Exception as e:
            logger.warning("Invalid UDP register packet", error=str(e))
            return
        
        # Get TCP client
        client = self._get_client(packet.client_id)
        if client is None:
            logger.warning(
                "UDP register for unknown client",
                client_id=packet.client_id,
                addr=addr,
            )
            return
        
        # Verify room membership
        client_room = self.room_manager.get_client_room_id(packet.client_id)
        if client_room != packet.room_id:
            logger.warning(
                "UDP register with wrong room",
                client_id=packet.client_id,
                claimed_room=packet.room_id,
                actual_room=client_room,
            )
            return
        
        # Register UDP address
        self._register_addr(packet.client_id, addr)
        client.udp_addr = addr
        
        logger.info(
            "UDP address registered",
            client_id=packet.client_id,
            addr=addr,
        )
        
        metrics = get_metrics()
        metrics.udp_clients_active = len(self._client_to_addr)
    
    async def _handle_input(
        self,
        data: dict,
        addr: Tuple[str, int],
        raw_data: bytes,
    ) -> None:
        """Handle input packet from REGULAR client."""
        # Look up client from address
        client_id = self._addr_to_client.get(addr)
        if client_id is None:
            logger.debug("Input from unregistered UDP addr", addr=addr)
            return
        
        client = self._get_client(client_id)
        if client is None:
            logger.warning("Input from unknown client", client_id=client_id)
            return
        
        try:
            packet = InputPacket.model_validate(data)
        except Exception as e:
            logger.warning("Invalid input packet", error=str(e))
            metrics = get_metrics()
            metrics.packets_dropped_invalid += 1
            return
        
        # Validate packet
        result = self.packet_validator.validate_packet_full(
            client,
            raw_data,
            packet.timestamp,
            packet.seq_num,
            is_input=True,
        )
        
        if not result.is_valid:
            metrics = get_metrics()
            if "rate limit" in (result.error or "").lower():
                metrics.packets_dropped_rate_limit += 1
            elif "duplicate" in (result.error or "").lower():
                metrics.packets_dropped_duplicate += 1
            elif "stale" in (result.error or "").lower():
                metrics.packets_dropped_stale += 1
            else:
                metrics.packets_dropped_invalid += 1
            return
        
        # Verify sender is not host (hosts don't send inputs to themselves)
        if self.room_manager.is_host(client_id, packet.room_id):
            logger.warning(
                "Host trying to send input packet",
                client_id=client_id,
                room_id=packet.room_id,
            )
            return
        
        # Forward to host
        host_id = self.room_manager.get_host_id(packet.room_id)
        if host_id is None:
            logger.warning(
                "No host for room",
                room_id=packet.room_id,
            )
            return
        
        host_addr = self._client_to_addr.get(host_id)
        if host_addr is None:
            logger.debug(
                "Host UDP address not registered",
                host_id=host_id,
            )
            return
        
        # Forward the input packet to host
        self._protocol.send_to(raw_data, host_addr)
        
        logger.debug(
            "Input forwarded to host",
            from_client=client_id,
            to_host=host_id,
            tick=packet.tick,
        )
    
    async def _handle_snapshot(
        self,
        data: dict,
        addr: Tuple[str, int],
        raw_data: bytes,
    ) -> None:
        """Handle state snapshot from HOST."""
        # Look up client from address
        client_id = self._addr_to_client.get(addr)
        if client_id is None:
            logger.debug("Snapshot from unregistered UDP addr", addr=addr)
            return
        
        client = self._get_client(client_id)
        if client is None:
            logger.warning("Snapshot from unknown client", client_id=client_id)
            return
        
        try:
            packet = StateSnapshot.model_validate(data)
        except Exception as e:
            logger.warning("Invalid snapshot packet", error=str(e))
            metrics = get_metrics()
            metrics.packets_dropped_invalid += 1
            return
        
        # Validate packet basics
        result = self.packet_validator.validate_packet_full(
            client,
            raw_data,
            packet.timestamp,
            packet.seq_num,
            is_input=False,
        )
        
        if not result.is_valid:
            metrics = get_metrics()
            if "rate limit" in (result.error or "").lower():
                metrics.packets_dropped_rate_limit += 1
            elif "duplicate" in (result.error or "").lower():
                metrics.packets_dropped_duplicate += 1
            elif "stale" in (result.error or "").lower():
                metrics.packets_dropped_stale += 1
            else:
                metrics.packets_dropped_invalid += 1
            return
        
        # Verify sender is host
        if not self.room_manager.is_host(client_id, packet.room_id):
            logger.warning(
                "Non-host trying to send snapshot",
                client_id=client_id,
                room_id=packet.room_id,
            )
            return
        
        # Get expected player count
        room = self.room_manager.get_room(packet.room_id)
        expected_player_count = room.player_count if room else None
        
        # Validate state content
        state_result = self.state_validator.validate_snapshot(
            packet,
            expected_player_count=expected_player_count,
            raw_size=len(raw_data),
        )
        
        if not state_result.is_valid:
            logger.warning(
                "Invalid state snapshot",
                room_id=packet.room_id,
                error=state_result.error,
            )
            metrics = get_metrics()
            metrics.packets_dropped_invalid += 1
            return
        
        # Log warnings but continue
        if state_result.warnings:
            logger.debug(
                "Snapshot validated with warnings",
                room_id=packet.room_id,
                warnings=state_result.warnings,
            )
        
        # Broadcast to all REGULAR clients
        regular_clients = self.room_manager.get_regular_client_ids(packet.room_id)
        
        for regular_id in regular_clients:
            regular_addr = self._client_to_addr.get(regular_id)
            if regular_addr:
                self._protocol.send_to(raw_data, regular_addr)
        
        logger.debug(
            "Snapshot broadcast",
            room_id=packet.room_id,
            tick=packet.tick,
            recipients=len(regular_clients),
        )
    
    def _register_addr(
        self,
        client_id: str,
        addr: Tuple[str, int],
    ) -> None:
        """Register UDP address for a client."""
        # Clean up old mapping if exists
        old_addr = self._client_to_addr.get(client_id)
        if old_addr:
            self._addr_to_client.pop(old_addr, None)
        
        # Set new mapping
        self._addr_to_client[addr] = client_id
        self._client_to_addr[client_id] = addr
    
    def unregister_client(self, client_id: str) -> None:
        """Unregister a client's UDP address."""
        addr = self._client_to_addr.pop(client_id, None)
        if addr:
            self._addr_to_client.pop(addr, None)
            logger.debug("UDP address unregistered", client_id=client_id)
        
        metrics = get_metrics()
        metrics.udp_clients_active = len(self._client_to_addr)
