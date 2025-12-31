"""Tests for RoomManager."""

import pytest
from relay_server.room_manager import RoomManager


class TestRoomManager:
    """Test suite for RoomManager."""
    
    @pytest.mark.asyncio
    async def test_create_room(self, room_manager: RoomManager):
        """Test room creation."""
        result = await room_manager.create_room("client1")
        
        assert result.success is True
        assert result.room_id is not None
        assert len(result.room_id) == 8
        assert result.room is not None
        assert result.room.host_client_id == "client1"
    
    @pytest.mark.asyncio
    async def test_create_room_already_in_room(self, room_manager: RoomManager):
        """Test that a client can't create a room if already in one."""
        await room_manager.create_room("client1")
        result = await room_manager.create_room("client1")
        
        assert result.success is False
        assert "Already in room" in result.error
    
    @pytest.mark.asyncio
    async def test_join_room(self, room_manager: RoomManager):
        """Test joining an existing room."""
        create_result = await room_manager.create_room("host")
        room_id = create_result.room_id
        
        join_result = await room_manager.join_room(room_id, "client1")
        
        assert join_result.success is True
        assert join_result.room_id == room_id
        
        room = room_manager.get_room(room_id)
        assert "client1" in room.regular_clients
        assert room.player_count == 2
    
    @pytest.mark.asyncio
    async def test_join_nonexistent_room(self, room_manager: RoomManager):
        """Test joining a room that doesn't exist."""
        result = await room_manager.join_room("FAKE1234", "client1")
        
        assert result.success is False
        assert "not found" in result.error.lower()
    
    @pytest.mark.asyncio
    async def test_join_full_room(self, room_manager: RoomManager):
        """Test joining a full room."""
        create_result = await room_manager.create_room("host", max_players=2)
        room_id = create_result.room_id
        
        await room_manager.join_room(room_id, "client1")
        result = await room_manager.join_room(room_id, "client2")
        
        assert result.success is False
        assert "full" in result.error.lower()
    
    @pytest.mark.asyncio
    async def test_leave_room_regular_client(self, room_manager: RoomManager):
        """Test regular client leaving room."""
        create_result = await room_manager.create_room("host")
        room_id = create_result.room_id
        await room_manager.join_room(room_id, "client1")
        
        leave_result = await room_manager.leave_room("client1", notify_others=False)
        
        assert leave_result.success is True
        
        room = room_manager.get_room(room_id)
        assert room is not None  # Room still exists
        assert "client1" not in room.regular_clients
    
    @pytest.mark.asyncio
    async def test_leave_room_host_destroys_room(self, room_manager: RoomManager):
        """Test that host leaving destroys the room."""
        create_result = await room_manager.create_room("host")
        room_id = create_result.room_id
        await room_manager.join_room(room_id, "client1")
        
        leave_result = await room_manager.leave_room("host", notify_others=False)
        
        assert leave_result.success is True
        
        room = room_manager.get_room(room_id)
        assert room is None  # Room destroyed
    
    @pytest.mark.asyncio
    async def test_is_host(self, room_manager: RoomManager):
        """Test host identification."""
        create_result = await room_manager.create_room("host")
        room_id = create_result.room_id
        await room_manager.join_room(room_id, "client1")
        
        assert room_manager.is_host("host", room_id) is True
        assert room_manager.is_host("client1", room_id) is False
    
    @pytest.mark.asyncio
    async def test_get_regular_client_ids(self, room_manager: RoomManager):
        """Test getting regular client IDs."""
        create_result = await room_manager.create_room("host")
        room_id = create_result.room_id
        await room_manager.join_room(room_id, "client1")
        await room_manager.join_room(room_id, "client2")
        
        regular_ids = room_manager.get_regular_client_ids(room_id)
        
        assert regular_ids == {"client1", "client2"}
    
    @pytest.mark.asyncio
    async def test_room_count(self, room_manager: RoomManager):
        """Test room counting."""
        assert room_manager.room_count == 0
        
        await room_manager.create_room("host1")
        assert room_manager.room_count == 1
        
        await room_manager.create_room("host2")
        assert room_manager.room_count == 2
    
    @pytest.mark.asyncio
    async def test_client_count(self, room_manager: RoomManager):
        """Test client counting."""
        assert room_manager.client_count == 0
        
        create_result = await room_manager.create_room("host")
        assert room_manager.client_count == 1
        
        await room_manager.join_room(create_result.room_id, "client1")
        assert room_manager.client_count == 2
