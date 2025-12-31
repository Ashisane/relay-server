"""Tests for PacketValidator."""

import pytest
import time
from unittest.mock import Mock

from relay_server.validation.packet_validator import PacketValidator
from relay_server.models.client import ConnectedClient


class TestPacketValidator:
    """Test suite for PacketValidator."""
    
    def test_validate_size_valid(self, packet_validator: PacketValidator):
        """Test valid packet size."""
        data = b"x" * 1000
        result = packet_validator.validate_size(data)
        
        assert result.is_valid is True
    
    def test_validate_size_too_large(self, packet_validator: PacketValidator):
        """Test packet exceeding max size."""
        data = b"x" * 100000  # 100KB
        result = packet_validator.validate_size(data)
        
        assert result.is_valid is False
        assert "too large" in result.error.lower()
    
    def test_validate_size_too_small(self, packet_validator: PacketValidator):
        """Test packet smaller than minimum."""
        data = b"xy"  # Only 2 bytes
        result = packet_validator.validate_size(data)
        
        assert result.is_valid is False
        assert "too small" in result.error.lower()
    
    def test_validate_timestamp_valid(self, packet_validator: PacketValidator):
        """Test valid timestamp."""
        result = packet_validator.validate_timestamp(time.time(), "client1")
        
        assert result.is_valid is True
    
    def test_validate_timestamp_stale(self, packet_validator: PacketValidator):
        """Test stale packet timestamp."""
        old_time = time.time() - 10.0  # 10 seconds ago
        result = packet_validator.validate_timestamp(old_time, "client1")
        
        assert result.is_valid is False
        assert result.should_drop is True
        assert "stale" in result.error.lower()
    
    def test_validate_timestamp_future(self, packet_validator: PacketValidator):
        """Test future timestamp (clock skew)."""
        future_time = time.time() + 10.0  # 10 seconds in future
        result = packet_validator.validate_timestamp(future_time, "client1")
        
        assert result.is_valid is False
        assert "future" in result.error.lower()
    
    def test_validate_rate_limit_under(self, packet_validator: PacketValidator):
        """Test client under rate limit."""
        mock_transport = Mock()
        client = ConnectedClient(
            client_id="client1",
            player_name="Player 1",
            tcp_transport=mock_transport,
        )
        
        result = packet_validator.validate_rate_limit(client)
        
        assert result.is_valid is True
    
    def test_validate_rate_limit_exceeded(self, packet_validator: PacketValidator):
        """Test client exceeding rate limit."""
        mock_transport = Mock()
        client = ConnectedClient(
            client_id="client1",
            player_name="Player 1",
            tcp_transport=mock_transport,
        )
        
        # Add many packet timestamps
        current_time = time.time()
        client.packet_timestamps = [current_time] * 150  # Way over limit
        
        result = packet_validator.validate_rate_limit(client)
        
        assert result.is_valid is False
        assert result.should_drop is True
        assert "rate limit" in result.error.lower()
    
    def test_validate_sequence_valid(self, packet_validator: PacketValidator):
        """Test valid sequence number."""
        mock_transport = Mock()
        client = ConnectedClient(
            client_id="client1",
            player_name="Player 1",
            tcp_transport=mock_transport,
        )
        client.last_input_seq = 5
        
        result = packet_validator.validate_sequence(client, 6, is_input=True)
        
        assert result.is_valid is True
        assert client.last_input_seq == 6
    
    def test_validate_sequence_out_of_order(self, packet_validator: PacketValidator):
        """Test out-of-order sequence number."""
        mock_transport = Mock()
        client = ConnectedClient(
            client_id="client1",
            player_name="Player 1",
            tcp_transport=mock_transport,
        )
        client.last_input_seq = 10
        
        result = packet_validator.validate_sequence(client, 5, is_input=True)
        
        assert result.is_valid is False
        assert result.should_drop is True
    
    def test_validate_sequence_duplicate(self, packet_validator: PacketValidator):
        """Test duplicate sequence number."""
        mock_transport = Mock()
        client = ConnectedClient(
            client_id="client1",
            player_name="Player 1",
            tcp_transport=mock_transport,
        )
        client.last_input_seq = 10
        
        result = packet_validator.validate_sequence(client, 10, is_input=True)
        
        assert result.is_valid is False
        assert result.should_drop is True
    
    def test_validate_duplicate_first_packet(self, packet_validator: PacketValidator):
        """Test first packet is not marked as duplicate."""
        data = b"unique_packet_data_12345"
        result = packet_validator.validate_duplicate("client1", data)
        
        assert result.is_valid is True
    
    def test_validate_duplicate_actual_duplicate(self, packet_validator: PacketValidator):
        """Test actual duplicate packet detection."""
        data = b"duplicate_packet_data"
        
        # First packet
        result1 = packet_validator.validate_duplicate("client1", data)
        assert result1.is_valid is True
        
        # Same packet again
        result2 = packet_validator.validate_duplicate("client1", data)
        assert result2.is_valid is False
        assert result2.should_drop is True
    
    def test_validate_full_valid(self, packet_validator: PacketValidator):
        """Test full validation with valid packet."""
        mock_transport = Mock()
        client = ConnectedClient(
            client_id="client1",
            player_name="Player 1",
            tcp_transport=mock_transport,
        )
        
        data = b"x" * 100
        result = packet_validator.validate_packet_full(
            client,
            data,
            time.time(),
            seq_num=1,
            is_input=True,
        )
        
        assert result.is_valid is True
        assert client.packets_received == 1
