"""Test configuration and fixtures."""

import pytest
import asyncio
from typing import AsyncGenerator

from relay_server.room_manager import RoomManager
from relay_server.heartbeat import HeartbeatManager
from relay_server.validation.packet_validator import PacketValidator
from relay_server.validation.state_validator import StateValidator
from relay_server.metrics import reset_metrics


@pytest.fixture(autouse=True)
def reset_metrics_fixture():
    """Reset metrics before each test."""
    reset_metrics()
    yield


@pytest.fixture
def room_manager() -> RoomManager:
    """Create a RoomManager instance."""
    return RoomManager()


@pytest.fixture
def heartbeat_manager() -> HeartbeatManager:
    """Create a HeartbeatManager instance."""
    return HeartbeatManager()


@pytest.fixture
def packet_validator() -> PacketValidator:
    """Create a PacketValidator instance."""
    return PacketValidator()


@pytest.fixture
def state_validator() -> StateValidator:
    """Create a StateValidator instance."""
    return StateValidator()


@pytest.fixture
def event_loop():
    """Create an event loop for async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
