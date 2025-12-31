"""Player entity representation."""

from dataclasses import dataclass, field
from typing import Optional, Tuple
import config


@dataclass
class Player:
    """Represents a player in the game world."""
    
    client_id: str
    name: str
    x: float = 250.0
    y: float = 250.0
    is_host: bool = False
    is_local: bool = False
    
    # Movement
    velocity_x: float = 0.0
    velocity_y: float = 0.0
    
    # Interpolation targets (for remote players)
    target_x: float = 250.0
    target_y: float = 250.0
    
    # Visual
    color: Tuple[int, int, int] = field(default_factory=lambda: config.PLAYER_COLORS[0])
    color_index: int = 0
    
    def update(self, dt: float) -> None:
        """
        Update player position.
        
        For local player: Apply velocity directly.
        For remote players: Interpolate towards target.
        
        Args:
            dt: Delta time in seconds
        """
        if self.is_local:
            # Apply velocity
            self.x += self.velocity_x * dt
            self.y += self.velocity_y * dt
            
            # Clamp to game area
            half_size = config.PLAYER_SIZE / 2
            self.x = max(half_size, min(config.GAME_AREA_WIDTH - half_size, self.x))
            self.y = max(half_size, min(config.GAME_AREA_HEIGHT - half_size, self.y))
            
            # Update targets to match
            self.target_x = self.x
            self.target_y = self.y
        else:
            # Interpolate towards target
            self.interpolate(dt)
    
    def interpolate(self, dt: float) -> None:
        """
        Interpolate position towards target.
        
        Used by REGULAR clients to smoothly move towards authoritative position.
        
        Args:
            dt: Delta time in seconds
        """
        lerp_speed = 15.0  # Adjust for smoothness
        self.x += (self.target_x - self.x) * lerp_speed * dt
        self.y += (self.target_y - self.y) * lerp_speed * dt
    
    def apply_input(self, inputs: dict, dt: float) -> None:
        """
        Apply input to the player (HOST simulation).
        
        Args:
            inputs: Input dictionary with movement keys
            dt: Delta time in seconds
        """
        speed = config.MOVEMENT_SPEED
        
        vx = 0.0
        vy = 0.0
        
        if inputs.get("up"):
            vy -= speed
        if inputs.get("down"):
            vy += speed
        if inputs.get("left"):
            vx -= speed
        if inputs.get("right"):
            vx += speed
        
        # Apply velocity
        self.x += vx * dt
        self.y += vy * dt
        
        # Clamp to game area
        half_size = config.PLAYER_SIZE / 2
        self.x = max(half_size, min(config.GAME_AREA_WIDTH - half_size, self.x))
        self.y = max(half_size, min(config.GAME_AREA_HEIGHT - half_size, self.y))
        
        # Keep interpolation target in sync (prevents interpolate() from pulling back)
        self.target_x = self.x
        self.target_y = self.y
    
    def set_target(self, x: float, y: float) -> None:
        """Set interpolation target position."""
        self.target_x = x
        self.target_y = y
    
    def get_render_rect(self) -> Tuple[int, int, int, int]:
        """Get render rectangle (x, y, width, height)."""
        size = config.PLAYER_SIZE
        return (
            int(self.x - size / 2),
            int(self.y - size / 2),
            size,
            size,
        )
    
    def to_state_dict(self) -> dict:
        """Convert to state dictionary for network transmission."""
        return {
            "client_id": self.client_id,
            "name": self.name,
            "is_host": self.is_host,
            "position_x": self.x,
            "position_y": self.y,
            "position_z": 0.0,
            "velocity_x": self.velocity_x,
            "velocity_y": self.velocity_y,
            "velocity_z": 0.0,
            "rotation": 0.0,
        }
    
    @classmethod
    def from_state_dict(cls, data: dict, existing: Optional["Player"] = None) -> "Player":
        """Create or update player from state dictionary."""
        if existing:
            # Update existing player's target position
            existing.set_target(
                data.get("position_x", existing.target_x),
                data.get("position_y", existing.target_y),
            )
            return existing
        
        return cls(
            client_id=data.get("client_id", "unknown"),
            name="Player",
            x=data.get("position_x", 250.0),
            y=data.get("position_y", 250.0),
        )
