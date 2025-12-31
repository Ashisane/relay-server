"""Main game loop with pygame and asyncio integration."""

import asyncio
import pygame
import uuid
import sys
import time
from enum import Enum, auto

import config
from game.state import GameState
from network.tcp_client import TCPClient
from network.udp_client import UDPClient
from ui.menu import MenuScreen, MenuState
from ui.game_screen import GameScreen
from ui.debug_panel import DebugPanel


class AppState(Enum):
    """Application state."""
    MENU = auto()
    GAME = auto()


class TestClient:
    """
    Main test client application.
    
    Integrates pygame with asyncio for simultaneous
    rendering and network operations.
    """
    
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("Multiplayer Test Client")
        
        self.screen = pygame.display.set_mode(
            (config.SCREEN_WIDTH, config.SCREEN_HEIGHT)
        )
        self.clock = pygame.time.Clock()
        self.running = True
        
        # Application state
        self.app_state = AppState.MENU
        
        # Game state
        self.game_state = GameState()
        
        # Network
        self.tcp_client = TCPClient()
        self.udp_client = UDPClient()
        self.client_id = str(uuid.uuid4())[:8]
        
        # UI
        self.menu_screen = MenuScreen()
        self.game_screen = GameScreen()
        self.debug_panel = DebugPanel()
        
        # Set up callbacks
        self._setup_callbacks()
        
        # Timing
        self.last_snapshot_time = 0.0
        self.snapshot_interval = 1.0 / config.SNAPSHOT_RATE
        self.last_input_time = 0.0
        self.input_interval = 1.0 / config.TICK_RATE
    
    def _setup_callbacks(self) -> None:
        """Set up network and UI callbacks."""
        # Menu callbacks
        self.menu_screen.on_create_room = self._on_create_room
        self.menu_screen.on_join_room = self._on_join_room
        
        # Game screen callbacks
        self.game_screen.on_leave = self._on_leave_room
        
        # TCP callbacks
        self.tcp_client.on_connected = self._on_tcp_connected
        self.tcp_client.on_disconnected = self._on_tcp_disconnected
        self.tcp_client.on_room_created = self._on_room_created
        self.tcp_client.on_room_joined = self._on_room_joined
        self.tcp_client.on_room_closed = self._on_room_closed
        self.tcp_client.on_player_joined = self._on_player_joined
        self.tcp_client.on_player_left = self._on_player_left
        self.tcp_client.on_error = self._on_error
        
        # UDP callbacks
        self.udp_client.on_input_received = self._on_input_received
        self.udp_client.on_snapshot_received = self._on_snapshot_received
    
    async def run(self) -> None:
        """Main game loop."""
        target_frame_time = 1.0 / config.TICK_RATE
        last_time = time.time()
        
        while self.running:
            current_time = time.time()
            dt = current_time - last_time
            last_time = current_time
            
            # Handle events
            self._handle_events()
            
            # Update
            await self._update(dt)
            
            # Draw
            self._draw()
            
            pygame.display.flip()
            
            # Non-blocking frame timing - allows asyncio to process I/O
            elapsed = time.time() - current_time
            sleep_time = max(0, target_frame_time - elapsed)
            await asyncio.sleep(sleep_time)
        
        # Cleanup
        await self._cleanup()
    
    def _handle_events(self) -> None:
        """Handle pygame events."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if self.app_state == AppState.GAME:
                        asyncio.create_task(self._leave_room())
            
            # Route to appropriate screen
            if self.app_state == AppState.MENU:
                self.menu_screen.handle_event(event)
            elif self.app_state == AppState.GAME:
                self.game_screen.handle_event(event)
    
    async def _update(self, dt: float) -> None:
        """Update game state."""
        if self.app_state == AppState.MENU:
            self.menu_screen.update(dt)
        
        elif self.app_state == AppState.GAME:
            # Handle input
            self._handle_game_input()
            
            # Update game state
            self.game_state.update(dt)
            
            # Network operations
            current_time = time.time()
            
            if self.game_state.is_host:
                # HOST: Send snapshots
                if current_time - self.last_snapshot_time >= self.snapshot_interval:
                    self._send_snapshot()
                    self.last_snapshot_time = current_time
            else:
                # REGULAR: Send inputs
                if current_time - self.last_input_time >= self.input_interval:
                    self._send_input()
                    self.last_input_time = current_time
        
        # Update debug panel
        self.debug_panel.update_fps(dt)
        self.debug_panel.update_network_stats(
            self.tcp_client.packets_sent,
            self.tcp_client.packets_received,
            self.udp_client.packets_sent,
            self.udp_client.packets_received,
            self.tcp_client.connected,
        )
    
    def _handle_game_input(self) -> None:
        """Handle game input (WASD/Arrows)."""
        keys = pygame.key.get_pressed()
        
        inputs = {
            "up": keys[pygame.K_w] or keys[pygame.K_UP],
            "down": keys[pygame.K_s] or keys[pygame.K_DOWN],
            "left": keys[pygame.K_a] or keys[pygame.K_LEFT],
            "right": keys[pygame.K_d] or keys[pygame.K_RIGHT],
        }
        
        self.game_state.apply_local_input(inputs)
    
    def _draw(self) -> None:
        """Draw the current screen."""
        if self.app_state == AppState.MENU:
            self.menu_screen.draw(self.screen)
        
        elif self.app_state == AppState.GAME:
            self.game_screen.draw(self.screen, self.game_state)
            self.debug_panel.draw(self.screen, self.game_state)
    
    # ==========================================================================
    # Menu Actions
    # ==========================================================================
    
    def _on_create_room(self) -> None:
        """Handle create room button."""
        asyncio.create_task(self._create_room())
    
    def _on_join_room(self, room_id: str) -> None:
        """Handle join room button."""
        # Store room_id for later
        self.tcp_client.room_id = room_id
        asyncio.create_task(self._join_room(room_id))
    
    def _on_leave_room(self) -> None:
        """Handle leave room button."""
        asyncio.create_task(self._leave_room())
    
    async def _create_room(self) -> None:
        """Create a new room."""
        # Connect if not connected
        if not self.tcp_client.connected:
            username = self.menu_screen.get_username()
            success = await self.tcp_client.connect(self.client_id, username)
            if not success:
                return
        
        await self.tcp_client.create_room()
    
    async def _join_room(self, room_id: str) -> None:
        """Join an existing room."""
        # Connect if not connected
        if not self.tcp_client.connected:
            username = self.menu_screen.get_username()
            success = await self.tcp_client.connect(self.client_id, username)
            if not success:
                return
        
        await self.tcp_client.join_room(room_id)
    
    async def _leave_room(self) -> None:
        """Leave the current room."""
        await self.tcp_client.leave_room()
        await self.udp_client.disconnect()
        
        self.game_state.reset()
        self.app_state = AppState.MENU
        self.menu_screen.show_lobby()
    
    def _send_snapshot(self) -> None:
        """Send state snapshot (HOST only)."""
        if not self.game_state.is_host:
            return
        
        tick, players = self.game_state.generate_snapshot()
        self.udp_client.send_snapshot(tick, players)
    
    def _send_input(self) -> None:
        """Send input to HOST (REGULAR only)."""
        if self.game_state.is_host:
            return
        
        inputs = self.game_state.get_input_for_send()
        self.udp_client.send_input(self.game_state.current_tick, inputs)
    
    # ==========================================================================
    # TCP Callbacks
    # ==========================================================================
    
    def _on_tcp_connected(self) -> None:
        """Handle TCP connection established."""
        print(f"[TCP] Connected as {self.client_id}")
    
    def _on_tcp_disconnected(self, reason: str) -> None:
        """Handle TCP disconnection."""
        print(f"[TCP] Disconnected: {reason}")
        self.game_state.reset()
        self.app_state = AppState.MENU
        self.menu_screen.show_error(f"Disconnected: {reason}")
    
    def _on_room_created(self, room_id: str) -> None:
        """Handle room created response."""
        print(f"[TCP] Room created: {room_id}")
        
        # Set up game state
        username = self.menu_screen.get_username()
        self.game_state.setup_room(room_id, self.client_id, username, is_host=True)
        
        # Start UDP
        asyncio.create_task(self._start_udp(room_id, is_host=True))
        
        # Switch to game
        self.app_state = AppState.GAME
    
    def _on_room_joined(self, room_id: str, is_host: bool, players: list) -> None:
        """Handle room joined response."""
        print(f"[TCP] Joined room: {room_id}, is_host: {is_host}")
        
        # Set up game state
        username = self.menu_screen.get_username()
        self.game_state.setup_room(room_id, self.client_id, username, is_host=is_host)
        
        # Add existing players
        for pinfo in players:
            if pinfo.get("client_id") != self.client_id:
                self.game_state.add_player(
                    pinfo.get("client_id"),
                    pinfo.get("player_name", "Player"),
                    is_host=pinfo.get("is_host", False),
                    is_local=False,
                )
        
        # Start UDP
        asyncio.create_task(self._start_udp(room_id, is_host=is_host))
        
        # Switch to game
        self.app_state = AppState.GAME
    
    def _on_room_closed(self, reason: str) -> None:
        """Handle room closed notification."""
        print(f"[TCP] Room closed: {reason}")
        
        # Clean up
        asyncio.create_task(self.udp_client.disconnect())
        self.game_state.reset()
        
        # Return to menu
        self.app_state = AppState.MENU
        self.menu_screen.show_error(reason)
    
    def _on_player_joined(self, player_id: str, player_name: str) -> None:
        """Handle player joined notification."""
        print(f"[TCP] Player joined: {player_name} ({player_id})")
        self.game_state.add_player(player_id, player_name, is_host=False, is_local=False)
    
    def _on_player_left(self, player_id: str) -> None:
        """Handle player left notification."""
        print(f"[TCP] Player left: {player_id}")
        self.game_state.remove_player(player_id)
    
    def _on_error(self, message: str) -> None:
        """Handle error from server."""
        print(f"[TCP] Error: {message}")
        self.menu_screen.show_error(message)
    
    # ==========================================================================
    # UDP Operations
    # ==========================================================================
    
    async def _start_udp(self, room_id: str, is_host: bool) -> None:
        """Start UDP client after room join."""
        success = await self.udp_client.connect(self.client_id, room_id, is_host)
        if not success:
            print("[UDP] Failed to connect")
    
    def _on_input_received(self, client_id: str, tick: int, inputs: dict) -> None:
        """Handle input received from REGULAR client (HOST only)."""
        self.game_state.receive_input(client_id, tick, inputs)
    
    def _on_snapshot_received(self, tick: int, players: list) -> None:
        """Handle snapshot received from HOST (REGULAR only)."""
        self.game_state.apply_snapshot(tick, players)
    
    # ==========================================================================
    # Cleanup
    # ==========================================================================
    
    async def _cleanup(self) -> None:
        """Clean up resources."""
        print("Cleaning up...")
        
        if self.tcp_client.connected:
            await self.tcp_client.disconnect()
        
        if self.udp_client.connected:
            await self.udp_client.disconnect()
        
        pygame.quit()


async def main():
    """Async main entry point."""
    client = TestClient()
    await client.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nShutdown by user")
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
