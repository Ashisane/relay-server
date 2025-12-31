"""State snapshot validation for HOST-sent game state."""

from typing import Optional, List
from dataclasses import dataclass
import structlog

from relay_server.models.packets import StateSnapshot, PlayerState
from relay_server.config import get_config


logger = structlog.get_logger(__name__)


@dataclass
class StateValidationResult:
    """Result of state snapshot validation."""
    
    is_valid: bool
    error: Optional[str] = None
    warnings: List[str] = None
    
    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []


class StateValidator:
    """
    Validates state snapshots from HOST before broadcasting.
    
    Checks performed:
    - Required fields present
    - Position bounds checking
    - Snapshot size validation
    - Player count validation
    - Reasonable value ranges
    """
    
    # Maximum reasonable values for game physics
    MAX_POSITION = 10000.0  # Far beyond any reasonable field
    MAX_VELOCITY = 1000.0   # Extremely fast
    MAX_SNAPSHOT_SIZE = 65536  # 64KB
    
    def __init__(self):
        self.config = get_config()
        
        logger.info(
            "StateValidator initialized",
            world_bounds=self.config.world_bounds,
        )
    
    def validate_snapshot(
        self,
        snapshot: StateSnapshot,
        expected_player_count: Optional[int] = None,
        raw_size: Optional[int] = None,
    ) -> StateValidationResult:
        """
        Perform full validation on a state snapshot.
        
        Args:
            snapshot: The state snapshot to validate
            expected_player_count: Expected number of players (if known)
            raw_size: Size of raw packet data (if known)
            
        Returns:
            StateValidationResult with validation status
        """
        warnings = []
        
        # Size validation
        if raw_size is not None and raw_size > self.MAX_SNAPSHOT_SIZE:
            logger.warning(
                "Snapshot too large",
                size=raw_size,
                max_size=self.MAX_SNAPSHOT_SIZE,
            )
            return StateValidationResult(
                is_valid=False,
                error=f"Snapshot too large: {raw_size} > {self.MAX_SNAPSHOT_SIZE}",
            )
        
        # Required fields - tick must be present and non-negative
        if snapshot.tick < 0:
            return StateValidationResult(
                is_valid=False,
                error="Invalid tick number: must be non-negative",
            )
        
        # Room ID must be present
        if not snapshot.room_id:
            return StateValidationResult(
                is_valid=False,
                error="Missing room_id in snapshot",
            )
        
        # Player count validation (if expected count known)
        if expected_player_count is not None:
            if len(snapshot.players) != expected_player_count:
                warnings.append(
                    f"Player count mismatch: got {len(snapshot.players)}, "
                    f"expected {expected_player_count}"
                )
                logger.warning(
                    "Player count mismatch in snapshot",
                    got=len(snapshot.players),
                    expected=expected_player_count,
                    room_id=snapshot.room_id,
                )
        
        # Validate each player state
        for i, player in enumerate(snapshot.players):
            result = self._validate_player_state(player, i)
            if not result.is_valid:
                return result
            warnings.extend(result.warnings)
        
        # Validate ball state if present
        if snapshot.ball is not None:
            result = self._validate_ball_state(snapshot.ball)
            if not result.is_valid:
                return result
            warnings.extend(result.warnings)
        
        # All checks passed
        if warnings:
            logger.debug(
                "Snapshot validated with warnings",
                room_id=snapshot.room_id,
                tick=snapshot.tick,
                warnings=warnings,
            )
        
        return StateValidationResult(is_valid=True, warnings=warnings)
    
    def _validate_player_state(
        self,
        player: PlayerState,
        index: int,
    ) -> StateValidationResult:
        """Validate a single player state."""
        warnings = []
        bounds = self.config.world_bounds
        min_x, min_y, max_x, max_y = bounds
        
        # Check client_id
        if not player.client_id:
            return StateValidationResult(
                is_valid=False,
                error=f"Player {index}: missing client_id",
            )
        
        # Position bounds check (warning, not error - physics might temporarily exceed)
        if not (min_x <= player.position_x <= max_x):
            if abs(player.position_x) > self.MAX_POSITION:
                return StateValidationResult(
                    is_valid=False,
                    error=f"Player {player.client_id}: position_x {player.position_x} is unreasonable",
                )
            warnings.append(
                f"Player {player.client_id}: position_x {player.position_x} outside world bounds"
            )
        
        if not (min_y <= player.position_y <= max_y):
            if abs(player.position_y) > self.MAX_POSITION:
                return StateValidationResult(
                    is_valid=False,
                    error=f"Player {player.client_id}: position_y {player.position_y} is unreasonable",
                )
            warnings.append(
                f"Player {player.client_id}: position_y {player.position_y} outside world bounds"
            )
        
        # Velocity sanity check
        if abs(player.velocity_x) > self.MAX_VELOCITY:
            return StateValidationResult(
                is_valid=False,
                error=f"Player {player.client_id}: velocity_x {player.velocity_x} is unreasonable",
            )
        
        if abs(player.velocity_y) > self.MAX_VELOCITY:
            return StateValidationResult(
                is_valid=False,
                error=f"Player {player.client_id}: velocity_y {player.velocity_y} is unreasonable",
            )
        
        return StateValidationResult(is_valid=True, warnings=warnings)
    
    def _validate_ball_state(self, ball) -> StateValidationResult:
        """Validate ball state."""
        warnings = []
        bounds = self.config.world_bounds
        min_x, min_y, max_x, max_y = bounds
        
        # Position bounds check
        if abs(ball.position_x) > self.MAX_POSITION:
            return StateValidationResult(
                is_valid=False,
                error=f"Ball position_x {ball.position_x} is unreasonable",
            )
        
        if abs(ball.position_y) > self.MAX_POSITION:
            return StateValidationResult(
                is_valid=False,
                error=f"Ball position_y {ball.position_y} is unreasonable",
            )
        
        if not (min_x <= ball.position_x <= max_x):
            warnings.append(f"Ball position_x {ball.position_x} outside world bounds")
        
        if not (min_y <= ball.position_y <= max_y):
            warnings.append(f"Ball position_y {ball.position_y} outside world bounds")
        
        # Velocity sanity check
        if abs(ball.velocity_x) > self.MAX_VELOCITY:
            return StateValidationResult(
                is_valid=False,
                error=f"Ball velocity_x {ball.velocity_x} is unreasonable",
            )
        
        if abs(ball.velocity_y) > self.MAX_VELOCITY:
            return StateValidationResult(
                is_valid=False,
                error=f"Ball velocity_y {ball.velocity_y} is unreasonable",
            )
        
        return StateValidationResult(is_valid=True, warnings=warnings)
    
    def validate_quick(self, snapshot: StateSnapshot) -> bool:
        """
        Quick validation for performance-critical paths.
        Only checks essential fields.
        
        Args:
            snapshot: The snapshot to validate
            
        Returns:
            True if snapshot passes quick validation
        """
        return (
            snapshot.tick >= 0
            and bool(snapshot.room_id)
            and len(snapshot.players) > 0
        )
