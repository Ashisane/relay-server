"""Packet validation for sanity checks, deduplication, and rate limiting."""

import time
from typing import Optional, Dict, Set, Tuple
from dataclasses import dataclass, field
import structlog

from relay_server.models.client import ConnectedClient
from relay_server.config import get_config


logger = structlog.get_logger(__name__)


@dataclass
class ValidationResult:
    """Result of packet validation."""
    
    is_valid: bool
    error: Optional[str] = None
    should_drop: bool = False  # True if packet should be silently dropped (not an error)


class PacketValidator:
    """
    Validates packets for sanity, deduplication, and rate limiting.
    
    Checks performed:
    - Size validation
    - Timestamp validation (staleness)
    - Rate limiting per client
    - Sequence number validation
    - Duplicate detection
    """
    
    def __init__(self):
        self.config = get_config()
        
        # Recent packet hashes for duplicate detection
        # Key: (client_id, packet_hash), Value: timestamp
        self._recent_packets: Dict[Tuple[str, int], float] = {}
        self._duplicate_window: float = 2.0  # seconds
        
        # Last cleanup time
        self._last_cleanup: float = time.time()
        self._cleanup_interval: float = 60.0  # seconds
        
        logger.info(
            "PacketValidator initialized",
            max_packet_size=self.config.max_packet_size,
            rate_limit_pps=self.config.rate_limit_pps,
            stale_threshold=self.config.stale_packet_threshold,
        )
    
    def validate_size(self, data: bytes) -> ValidationResult:
        """
        Validate packet size.
        
        Args:
            data: Raw packet data
            
        Returns:
            ValidationResult indicating if size is acceptable
        """
        if len(data) > self.config.max_packet_size:
            logger.warning(
                "Packet exceeds max size",
                size=len(data),
                max_size=self.config.max_packet_size,
            )
            return ValidationResult(
                is_valid=False,
                error=f"Packet too large: {len(data)} > {self.config.max_packet_size}",
            )
        
        if len(data) < 4:  # Minimum viable packet
            return ValidationResult(
                is_valid=False,
                error="Packet too small",
            )
        
        return ValidationResult(is_valid=True)
    
    def validate_timestamp(
        self,
        packet_timestamp: float,
        client_id: str,
    ) -> ValidationResult:
        """
        Validate packet timestamp for staleness.
        
        Args:
            packet_timestamp: Timestamp from packet
            client_id: Client who sent the packet
            
        Returns:
            ValidationResult indicating if timestamp is valid
        """
        current_time = time.time()
        age = current_time - packet_timestamp
        
        # Check for severely stale packets
        if age > self.config.stale_packet_threshold:
            logger.debug(
                "Stale packet detected",
                client_id=client_id,
                age_seconds=age,
                threshold=self.config.stale_packet_threshold,
            )
            return ValidationResult(
                is_valid=False,
                should_drop=True,
                error=f"Packet too stale: {age:.2f}s old",
            )
        
        # Check for future timestamps (clock skew tolerance: 5 seconds)
        if age < -5.0:
            logger.warning(
                "Packet from future detected",
                client_id=client_id,
                time_ahead=abs(age),
            )
            return ValidationResult(
                is_valid=False,
                error="Packet timestamp in future",
            )
        
        return ValidationResult(is_valid=True)
    
    def validate_rate_limit(self, client: ConnectedClient) -> ValidationResult:
        """
        Check if client is within rate limit.
        
        Args:
            client: The client to check
            
        Returns:
            ValidationResult indicating if rate limit is ok
        """
        if client.is_rate_limited(self.config.rate_limit_pps):
            logger.warning(
                "Client rate limited",
                client_id=client.client_id,
                limit=self.config.rate_limit_pps,
            )
            return ValidationResult(
                is_valid=False,
                should_drop=True,
                error="Rate limit exceeded",
            )
        
        return ValidationResult(is_valid=True)
    
    def validate_sequence(
        self,
        client: ConnectedClient,
        seq_num: int,
        is_input: bool = True,
    ) -> ValidationResult:
        """
        Validate sequence number for ordering.
        
        Args:
            client: The client who sent the packet
            seq_num: The sequence number
            is_input: True for input packets, False for snapshots
            
        Returns:
            ValidationResult indicating if sequence is valid
        """
        if not client.check_sequence(seq_num, is_input):
            logger.debug(
                "Out-of-order or duplicate packet",
                client_id=client.client_id,
                seq_num=seq_num,
                is_input=is_input,
            )
            return ValidationResult(
                is_valid=False,
                should_drop=True,
                error="Out-of-order or duplicate packet",
            )
        
        return ValidationResult(is_valid=True)
    
    def validate_duplicate(
        self,
        client_id: str,
        packet_data: bytes,
    ) -> ValidationResult:
        """
        Check for duplicate packets using content hashing.
        
        Args:
            client_id: The client who sent the packet
            packet_data: Raw packet data
            
        Returns:
            ValidationResult indicating if packet is unique
        """
        self._maybe_cleanup()
        
        packet_hash = hash(packet_data)
        key = (client_id, packet_hash)
        current_time = time.time()
        
        if key in self._recent_packets:
            last_seen = self._recent_packets[key]
            if current_time - last_seen < self._duplicate_window:
                logger.debug(
                    "Duplicate packet detected",
                    client_id=client_id,
                )
                return ValidationResult(
                    is_valid=False,
                    should_drop=True,
                    error="Duplicate packet",
                )
        
        self._recent_packets[key] = current_time
        return ValidationResult(is_valid=True)
    
    def validate_packet_full(
        self,
        client: ConnectedClient,
        data: bytes,
        packet_timestamp: float,
        seq_num: Optional[int] = None,
        is_input: bool = True,
    ) -> ValidationResult:
        """
        Perform full packet validation.
        
        Args:
            client: The client who sent the packet
            data: Raw packet data
            packet_timestamp: Timestamp from packet
            seq_num: Optional sequence number
            is_input: True for input packets, False for snapshots
            
        Returns:
            ValidationResult with overall validation status
        """
        # Size check
        result = self.validate_size(data)
        if not result.is_valid:
            return result
        
        # Timestamp check
        result = self.validate_timestamp(packet_timestamp, client.client_id)
        if not result.is_valid:
            return result
        
        # Rate limit check
        result = self.validate_rate_limit(client)
        if not result.is_valid:
            return result
        
        # Sequence check (if provided)
        if seq_num is not None:
            result = self.validate_sequence(client, seq_num, is_input)
            if not result.is_valid:
                return result
        
        # Duplicate check
        result = self.validate_duplicate(client.client_id, data)
        if not result.is_valid:
            return result
        
        # Record packet for rate limiting
        client.record_packet()
        
        return ValidationResult(is_valid=True)
    
    def _maybe_cleanup(self) -> None:
        """Periodically clean up old entries."""
        current_time = time.time()
        if current_time - self._last_cleanup > self._cleanup_interval:
            self._cleanup_old_entries()
            self._last_cleanup = current_time
    
    def _cleanup_old_entries(self) -> None:
        """Remove old entries from duplicate detection cache."""
        current_time = time.time()
        cutoff = current_time - self._duplicate_window
        
        old_count = len(self._recent_packets)
        self._recent_packets = {
            k: v for k, v in self._recent_packets.items()
            if v > cutoff
        }
        new_count = len(self._recent_packets)
        
        if old_count != new_count:
            logger.debug(
                "Cleaned duplicate cache",
                removed=old_count - new_count,
                remaining=new_count,
            )
