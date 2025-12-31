"""Tests for StateValidator."""

import pytest

from relay_server.validation.state_validator import StateValidator
from relay_server.models.packets import StateSnapshot, PlayerState, BallState


class TestStateValidator:
    """Test suite for StateValidator."""
    
    def test_validate_snapshot_valid(self, state_validator: StateValidator):
        """Test valid state snapshot."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(
                    client_id="player1",
                    position_x=50.0,
                    position_y=50.0,
                ),
            ],
            ball=BallState(
                position_x=50.0,
                position_y=50.0,
            ),
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        assert result.is_valid is True
        assert len(result.warnings) == 0
    
    def test_validate_snapshot_invalid_tick(self, state_validator: StateValidator):
        """Test that invalid tick is caught by Pydantic validation."""
        from pydantic import ValidationError
        
        # Invalid tick (-1) is caught by Pydantic at construction time
        # This is the expected behavior - validation happens at packet parse
        with pytest.raises(ValidationError):
            StateSnapshot(
                seq_num=1,
                tick=-1,  # Invalid - caught by Pydantic ge=0
                room_id="ROOM1234",
                players=[],
            )
    
    def test_validate_snapshot_missing_room_id(self, state_validator: StateValidator):
        """Test that empty room_id is caught by Pydantic validation."""
        from pydantic import ValidationError
        
        # Empty room_id is caught by Pydantic at construction time
        with pytest.raises(ValidationError):
            StateSnapshot(
                seq_num=1,
                tick=100,
                room_id="",  # Empty - caught by Pydantic min_length=1
                players=[],
            )

    
    def test_validate_snapshot_player_count_mismatch(self, state_validator: StateValidator):
        """Test snapshot with wrong player count."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(client_id="p1", position_x=50, position_y=50),
            ],
        )
        
        result = state_validator.validate_snapshot(snapshot, expected_player_count=3)
        
        # This is a warning, not an error
        assert result.is_valid is True
        assert len(result.warnings) > 0
        assert "mismatch" in result.warnings[0].lower()
    
    def test_validate_snapshot_player_out_of_bounds(self, state_validator: StateValidator):
        """Test snapshot with player outside world bounds."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(
                    client_id="player1",
                    position_x=150.0,  # Outside default bounds (0-100)
                    position_y=50.0,
                ),
            ],
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        # Out of bounds is a warning, not error
        assert result.is_valid is True
        assert len(result.warnings) > 0
        assert "outside" in result.warnings[0].lower()
    
    def test_validate_snapshot_player_unreasonable_position(self, state_validator: StateValidator):
        """Test snapshot with unreasonably large position."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(
                    client_id="player1",
                    position_x=50000.0,  # Way too far
                    position_y=50.0,
                ),
            ],
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        assert result.is_valid is False
        assert "unreasonable" in result.error.lower()
    
    def test_validate_snapshot_player_unreasonable_velocity(self, state_validator: StateValidator):
        """Test snapshot with unreasonably high velocity."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(
                    client_id="player1",
                    position_x=50.0,
                    position_y=50.0,
                    velocity_x=5000.0,  # Way too fast
                ),
            ],
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        assert result.is_valid is False
        assert "unreasonable" in result.error.lower()
    
    def test_validate_snapshot_ball_out_of_bounds(self, state_validator: StateValidator):
        """Test snapshot with ball outside bounds (warning only)."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(client_id="p1", position_x=50, position_y=50),
            ],
            ball=BallState(
                position_x=150.0,  # Outside bounds
                position_y=50.0,
            ),
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        assert result.is_valid is True
        assert len(result.warnings) > 0
    
    def test_validate_snapshot_ball_unreasonable(self, state_validator: StateValidator):
        """Test snapshot with unreasonable ball values."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(client_id="p1", position_x=50, position_y=50),
            ],
            ball=BallState(
                position_x=50000.0,  # Unreasonable
                position_y=50.0,
            ),
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        assert result.is_valid is False
        assert "unreasonable" in result.error.lower()
    
    def test_validate_snapshot_too_large(self, state_validator: StateValidator):
        """Test snapshot exceeding size limit."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(client_id="p1", position_x=50, position_y=50),
            ],
        )
        
        result = state_validator.validate_snapshot(snapshot, raw_size=100000)  # 100KB
        
        assert result.is_valid is False
        assert "too large" in result.error.lower()
    
    def test_validate_quick_valid(self, state_validator: StateValidator):
        """Test quick validation with valid snapshot."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(client_id="p1", position_x=50, position_y=50),
            ],
        )
        
        assert state_validator.validate_quick(snapshot) is True
    
    def test_validate_quick_empty_players(self, state_validator: StateValidator):
        """Test quick validation fails with no players."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[],  # Empty
        )
        
        assert state_validator.validate_quick(snapshot) is False
    
    def test_validate_player_missing_client_id(self, state_validator: StateValidator):
        """Test player with missing client_id."""
        snapshot = StateSnapshot(
            seq_num=1,
            tick=100,
            room_id="ROOM1234",
            players=[
                PlayerState(
                    client_id="",  # Missing
                    position_x=50.0,
                    position_y=50.0,
                ),
            ],
        )
        
        result = state_validator.validate_snapshot(snapshot)
        
        assert result.is_valid is False
        assert "client_id" in result.error.lower()
