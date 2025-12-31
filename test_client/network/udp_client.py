"""UDP client for game data transmission using asyncio DatagramProtocol."""

import asyncio
from typing import Optional, Callable, Dict, Any, Tuple

from network.packets import (
    PacketType,
    serialize_packet,
    deserialize_packet,
    udp_register_packet,
    input_packet,
    state_snapshot,
)
from config import SERVER_HOST, UDP_PORT


class UDPProtocol(asyncio.DatagramProtocol):
    """Asyncio UDP protocol handler."""
    
    def __init__(self, client: "UDPClient"):
        self.client = client
        self.transport: Optional[asyncio.DatagramTransport] = None
    
    def connection_made(self, transport: asyncio.DatagramTransport) -> None:
        """Called when connection is established."""
        self.transport = transport
    
    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        """Called when a datagram is received."""
        try:
            packet = deserialize_packet(data)
            self.client.packets_received += 1
            self.client._handle_packet(packet)
        except Exception as e:
            print(f"UDP packet parse error: {e}")
    
    def error_received(self, exc: Exception) -> None:
        """Called when an error is received."""
        print(f"UDP error: {exc}")
    
    def connection_lost(self, exc: Optional[Exception]) -> None:
        """Called when connection is lost."""
        if exc:
            print(f"UDP connection lost: {exc}")


class UDPClient:
    """
    UDP client for game data transmission.
    
    Sends input packets (REGULAR) or state snapshots (HOST).
    Receives state snapshots (REGULAR) or input packets (HOST).
    """
    
    def __init__(self):
        self.host = SERVER_HOST
        self.port = UDP_PORT
        self.server_addr = (self.host, self.port)
        
        self.transport: Optional[asyncio.DatagramTransport] = None
        self.protocol: Optional[UDPProtocol] = None
        self.connected = False
        self.registered = False
        
        self.client_id: Optional[str] = None
        self.room_id: Optional[str] = None
        self.is_host = False
        
        # Sequence numbers
        self.send_seq = 0
        self.last_recv_seq = -1
        
        # Callbacks
        self.on_input_received: Optional[Callable[[str, int, Dict], None]] = None
        self.on_snapshot_received: Optional[Callable[[int, list], None]] = None
        
        # Metrics
        self.packets_sent = 0
        self.packets_received = 0
        self.packets_dropped = 0
    
    async def connect(self, client_id: str, room_id: str, is_host: bool) -> bool:
        """
        Initialize UDP connection and register with server.
        
        Args:
            client_id: Client identifier
            room_id: Room to associate with
            is_host: Whether this client is the host
            
        Returns:
            True if successful
        """
        self.client_id = client_id
        self.room_id = room_id
        self.is_host = is_host
        
        try:
            loop = asyncio.get_running_loop()
            
            # Create UDP endpoint using DatagramProtocol
            self.transport, self.protocol = await loop.create_datagram_endpoint(
                lambda: UDPProtocol(self),
                remote_addr=self.server_addr,
            )
            
            self.connected = True
            print(f"[UDP] Connected to {self.server_addr}")
            
            # Send registration packet
            self._send_register()
            
            return True
            
        except Exception as e:
            print(f"UDP connect error: {e}")
            return False
    
    async def disconnect(self) -> None:
        """Disconnect UDP socket."""
        self.connected = False
        self.registered = False
        
        if self.transport:
            self.transport.close()
            self.transport = None
            self.protocol = None
        
        self.room_id = None
        self.send_seq = 0
        self.last_recv_seq = -1
    
    def send_input(self, tick: int, inputs: Dict[str, Any]) -> None:
        """
        Send input packet to relay (REGULAR client).
        
        Args:
            tick: Current game tick
            inputs: Input data (movement, actions)
        """
        if not self.connected or not self.client_id or not self.room_id:
            return
        
        self.send_seq += 1
        packet = input_packet(
            self.client_id,
            self.room_id,
            tick,
            self.send_seq,
            inputs,
        )
        self._send_packet(packet)
    
    def send_snapshot(self, tick: int, players: list) -> None:
        """
        Send state snapshot to relay (HOST client).
        
        Args:
            tick: Current game tick
            players: List of player state dicts
        """
        if not self.connected or not self.room_id:
            return
        
        self.send_seq += 1
        packet = state_snapshot(
            self.room_id,
            tick,
            self.send_seq,
            players,
        )
        self._send_packet(packet)
    
    def _send_register(self) -> None:
        """Send UDP registration packet."""
        if not self.client_id or not self.room_id:
            return
        
        self.send_seq += 1
        packet = udp_register_packet(self.client_id, self.room_id, self.send_seq)
        self._send_packet(packet)
        self.registered = True
        print(f"[UDP] Registered with room {self.room_id}")
    
    def _send_packet(self, packet: Dict[str, Any]) -> None:
        """Send a UDP packet."""
        if not self.transport:
            return
        
        try:
            data = serialize_packet(packet)
            self.transport.sendto(data)
            self.packets_sent += 1
        except Exception as e:
            print(f"UDP send error: {e}")
    
    def _handle_packet(self, packet: Dict[str, Any]) -> None:
        """Handle a received UDP packet."""
        packet_type = packet.get("packet_type")
        seq_num = packet.get("seq_num", 0)
        
        # Check for out-of-order/duplicate (simple check)
        if seq_num <= self.last_recv_seq:
            self.packets_dropped += 1
            return
        
        self.last_recv_seq = seq_num
        
        if packet_type == PacketType.INPUT_PACKET:
            # HOST receives input from REGULAR client
            if self.is_host and self.on_input_received:
                client_id = packet.get("client_id")
                tick = packet.get("tick", 0)
                inputs = packet.get("inputs", {})
                self.on_input_received(client_id, tick, inputs)
        
        elif packet_type == PacketType.STATE_SNAPSHOT:
            # REGULAR client receives snapshot from HOST
            if not self.is_host and self.on_snapshot_received:
                tick = packet.get("tick", 0)
                players = packet.get("players", [])
                self.on_snapshot_received(tick, players)
