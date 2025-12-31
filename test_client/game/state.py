"""Game state management."""

from typing import Dict, Optional, List, Tuple
import time
import config
from game.player import Player


class GameState:
    """
    Manages the game state including all players.
    
    Handles both HOST (authoritative) and REGULAR (predicted) modes.
    """
    
    def __init__(self):
        self.players: Dict[str, Player] = {}
        self.local_player_id: Optional[str] = None
        self.room_id: Optional[str] = None
        self.is_host: bool = False
        
        # Game tick
        self.current_tick: int = 0
        self.last_tick_time: float = time.time()
        
        # Input buffer for HOST (client_id -> latest inputs)
        self.pending_inputs: Dict[str, dict] = {}
        
        # Color assignment
        self._next_color_index: int = 0
        
        # Metrics
        self.snapshots_sent: int = 0
        self.snapshots_received: int = 0
        self.inputs_sent: int = 0
        self.inputs_received: int = 0
    
    def reset(self) -> None:
        """Reset the game state."""
        self.players.clear()
        self.local_player_id = None
        self.room_id = None
        self.is_host = False
        self.current_tick = 0
        self.pending_inputs.clear()
        self._next_color_index = 0
        self.snapshots_sent = 0
        self.snapshots_received = 0
        self.inputs_sent = 0
        self.inputs_received = 0
    
    def setup_room(
        self,
        room_id: str,
        local_player_id: str,
        local_player_name: str,
        is_host: bool,
    ) -> None:
        """
        Set up the game state for a room.
        
        Args:
            room_id: Room identifier
            local_player_id: Local player's client ID
            local_player_name: Local player's display name
            is_host: Whether local player is host
        """
        self.room_id = room_id
        self.local_player_id = local_player_id
        self.is_host = is_host
        self.current_tick = 0
        
        # Add local player
        self.add_player(
            local_player_id,
            local_player_name,
            is_host=is_host,
            is_local=True,
        )
    
    def add_player(
        self,
        client_id: str,
        name: str,
        is_host: bool = False,
        is_local: bool = False,
        x: float = 250.0,
        y: float = 250.0,
    ) -> Player:
        """
        Add a player to the game.
        
        Args:
            client_id: Player's client ID
            name: Player's display name
            is_host: Whether player is host
            is_local: Whether player is local
            x, y: Initial position
            
        Returns:
            The created Player
        """
        if client_id in self.players:
            return self.players[client_id]
        
        # Assign color
        if is_host:
            color = config.COLOR_HOST
            color_index = -1
        else:
            color_index = self._next_color_index % len(config.PLAYER_COLORS)
            color = config.PLAYER_COLORS[color_index]
            self._next_color_index += 1
        
        player = Player(
            client_id=client_id,
            name=name,
            x=x,
            y=y,
            is_host=is_host,
            is_local=is_local,
            color=color,
            color_index=color_index,
        )
        
        self.players[client_id] = player
        return player
    
    def remove_player(self, client_id: str) -> None:
        """Remove a player from the game."""
        self.players.pop(client_id, None)
        self.pending_inputs.pop(client_id, None)
    
    def get_local_player(self) -> Optional[Player]:
        """Get the local player."""
        if self.local_player_id:
            return self.players.get(self.local_player_id)
        return None
    
    def update(self, dt: float) -> None:
        """
        Update game state.
        
        For HOST: Applies pending inputs and updates all players.
        For REGULAR: Only interpolates remote players toward target positions.
        
        Args:
            dt: Delta time in seconds
        """
        if self.is_host:
            # HOST: Apply pending inputs and simulate all players
            for client_id, inputs in self.pending_inputs.items():
                player = self.players.get(client_id)
                if player and not player.is_local:
                    player.apply_input(inputs, dt)
            
            # Update all players (HOST simulates everyone)
            for player in self.players.values():
                player.update(dt)
            
            # Increment tick
            self.current_tick += 1
        else:
            # REGULAR: Only interpolate toward target positions
            # Do NOT simulate local player - we use HOST's authoritative state
            for player in self.players.values():
                player.interpolate(dt)
    
    def apply_local_input(self, inputs: dict) -> None:
        """
        Apply input from local player.
        
        Args:
            inputs: Input dictionary with movement keys
        """
        local_player = self.get_local_player()
        if not local_player:
            return
        
        # Set velocity based on input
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
        
        local_player.velocity_x = vx
        local_player.velocity_y = vy
    
    def receive_input(self, client_id: str, tick: int, inputs: dict) -> None:
        """
        Receive input from a remote player (HOST only).
        
        Args:
            client_id: Player who sent input
            tick: Game tick of input
            inputs: Input data
        """
        if self.is_host:
            self.pending_inputs[client_id] = inputs
            self.inputs_received += 1
    
    def apply_snapshot(self, tick: int, players: list) -> None:
        """
        Apply a state snapshot from HOST (REGULAR only).
        
        The HOST is authoritative - ALL player positions come from the snapshot,
        including the local player's position.
        
        Args:
            tick: Snapshot tick
            players: List of player state dicts
        """
        if self.is_host:
            return
        
        self.current_tick = tick
        self.snapshots_received += 1
        
        # Track which players are in snapshot
        snapshot_client_ids = set()
        
        for pdata in players:
            client_id = pdata.get("client_id")
            if not client_id:
                continue
            
            snapshot_client_ids.add(client_id)
            
            target_x = pdata.get("position_x", 250.0)
            target_y = pdata.get("position_y", 250.0)
            
            if client_id in self.players:
                # Update existing player - ALL players use authoritative state
                player = self.players[client_id]
                player.set_target(target_x, target_y)
            else:
                # Add new player
                is_host_player = pdata.get("is_host", False)
                self.add_player(
                    client_id=client_id,
                    name=pdata.get("name", "Player"),
                    is_host=is_host_player,
                    is_local=(client_id == self.local_player_id),
                    x=target_x,
                    y=target_y,
                )
        
        # Remove players not in snapshot (except local)
        to_remove = [
            cid for cid in self.players
            if cid not in snapshot_client_ids and cid != self.local_player_id
        ]
        for cid in to_remove:
            self.remove_player(cid)
    
    def generate_snapshot(self) -> Tuple[int, list]:
        """
        Generate a state snapshot (HOST only).
        
        Returns:
            Tuple of (tick, player_states)
        """
        self.snapshots_sent += 1
        
        player_states = [
            player.to_state_dict()
            for player in self.players.values()
        ]
        
        return self.current_tick, player_states
    
    def get_input_for_send(self) -> dict:
        """Get current input state for sending to HOST."""
        local_player = self.get_local_player()
        if not local_player:
            return {}
        
        self.inputs_sent += 1
        
        return {
            "up": local_player.velocity_y < 0,
            "down": local_player.velocity_y > 0,
            "left": local_player.velocity_x < 0,
            "right": local_player.velocity_x > 0,
        }
    
    @property
    def player_count(self) -> int:
        """Get number of players."""
        return len(self.players)
