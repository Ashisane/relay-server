"""Debug panel for network and game statistics."""

import pygame
from typing import Optional
from game.state import GameState
import config


class DebugPanel:
    """
    Debug panel showing network and game statistics.
    """
    
    def __init__(self):
        self.font = pygame.font.Font(None, 18)  # Smaller font
        self.title_font = pygame.font.Font(None, 22)
        
        # Panel position (right side of screen)
        self.x = config.GAME_AREA_WIDTH
        self.width = config.DEBUG_PANEL_WIDTH
        self.height = config.SCREEN_HEIGHT
        
        # Layout
        self.label_x = 10  # Label offset from panel x
        self.value_x = 95  # Value offset from panel x (closer)
        
        # Network stats
        self.tcp_packets_sent = 0
        self.tcp_packets_received = 0
        self.udp_packets_sent = 0
        self.udp_packets_received = 0
        self.connection_status = "Disconnected"
        self.ping_ms: Optional[float] = None
        
        # FPS tracking
        self.fps = 0.0
        self.frame_times = []
    
    def update_fps(self, dt: float) -> None:
        """Update FPS calculation."""
        self.frame_times.append(dt)
        if len(self.frame_times) > 60:
            self.frame_times.pop(0)
        
        if self.frame_times:
            avg_dt = sum(self.frame_times) / len(self.frame_times)
            self.fps = 1.0 / avg_dt if avg_dt > 0 else 0
    
    def update_network_stats(
        self,
        tcp_sent: int,
        tcp_recv: int,
        udp_sent: int,
        udp_recv: int,
        connected: bool,
        ping_ms: Optional[float] = None,
    ) -> None:
        """Update network statistics."""
        self.tcp_packets_sent = tcp_sent
        self.tcp_packets_received = tcp_recv
        self.udp_packets_sent = udp_sent
        self.udp_packets_received = udp_recv
        self.connection_status = "Connected" if connected else "Disconnected"
        self.ping_ms = ping_ms
    
    def draw(self, screen: pygame.Surface, game_state: GameState) -> None:
        """Draw the debug panel."""
        # Panel background
        panel_rect = pygame.Rect(self.x, 0, self.width, self.height)
        pygame.draw.rect(screen, config.COLOR_DEBUG_PANEL, panel_rect)
        pygame.draw.line(screen, config.COLOR_TEXT_DIM, (self.x, 0), (self.x, self.height), 2)
        
        y = 10
        line_height = 20  # Tighter spacing
        
        # Title
        title = self.title_font.render("Debug Panel", True, config.COLOR_TEXT)
        screen.blit(title, (self.x + 10, y))
        y += 30
        
        # Connection status
        status_color = config.COLOR_SUCCESS if "Connected" in self.connection_status else config.COLOR_ERROR
        self._draw_line(screen, "Status:", self.connection_status, y, status_color)
        y += line_height
        
        # Separator
        y += 5
        pygame.draw.line(screen, config.COLOR_TEXT_DIM, (self.x + 5, y), (self.x + self.width - 5, y))
        y += 10
        
        # Room info
        section = self.font.render("Room Info", True, config.COLOR_TEXT)
        screen.blit(section, (self.x + 10, y))
        y += line_height
        
        self._draw_line(screen, "Room:", game_state.room_id or "None", y)
        y += line_height
        self._draw_line(screen, "Role:", "HOST" if game_state.is_host else "PLAYER", y,
                        config.COLOR_SUCCESS if game_state.is_host else config.COLOR_TEXT)
        y += line_height
        self._draw_line(screen, "Players:", str(game_state.player_count), y)
        y += line_height
        self._draw_line(screen, "Tick:", str(game_state.current_tick), y)
        y += line_height
        
        # Separator
        y += 5
        pygame.draw.line(screen, config.COLOR_TEXT_DIM, (self.x + 5, y), (self.x + self.width - 5, y))
        y += 10
        
        # Network stats
        section = self.font.render("Network", True, config.COLOR_TEXT)
        screen.blit(section, (self.x + 10, y))
        y += line_height
        
        self._draw_line(screen, "TCP Sent:", str(self.tcp_packets_sent), y)
        y += line_height
        self._draw_line(screen, "TCP Recv:", str(self.tcp_packets_received), y)
        y += line_height
        self._draw_line(screen, "UDP Sent:", str(self.udp_packets_sent), y)
        y += line_height
        self._draw_line(screen, "UDP Recv:", str(self.udp_packets_received), y)
        y += line_height
        
        # Separator
        y += 5
        pygame.draw.line(screen, config.COLOR_TEXT_DIM, (self.x + 5, y), (self.x + self.width - 5, y))
        y += 10
        
        # Game stats
        section = self.font.render("Game Stats", True, config.COLOR_TEXT)
        screen.blit(section, (self.x + 10, y))
        y += line_height
        
        self._draw_line(screen, "FPS:", f"{self.fps:.0f}", y)
        y += line_height
        self._draw_line(screen, "Snap Out:", str(game_state.snapshots_sent), y)
        y += line_height
        self._draw_line(screen, "Snap In:", str(game_state.snapshots_received), y)
        y += line_height
        self._draw_line(screen, "Inp Sent:", str(game_state.inputs_sent), y)
        y += line_height
        self._draw_line(screen, "Inp Recv:", str(game_state.inputs_received), y)
        y += line_height
        
        # Controls at bottom (simpler)
        y = self.height - 50
        pygame.draw.line(screen, config.COLOR_TEXT_DIM, (self.x + 5, y), (self.x + self.width - 5, y))
        y += 10
        
        help_text = self.font.render("WASD: Move | ESC: Leave", True, config.COLOR_TEXT_DIM)
        screen.blit(help_text, (self.x + 10, y))
    
    def _draw_line(
        self,
        screen: pygame.Surface,
        label: str,
        value: str,
        y: int,
        value_color=None,
    ) -> None:
        """Draw a label: value line."""
        if value_color is None:
            value_color = config.COLOR_TEXT
        
        label_surf = self.font.render(label, True, config.COLOR_TEXT_DIM)
        value_surf = self.font.render(value, True, value_color)
        
        screen.blit(label_surf, (self.x + self.label_x, y))
        screen.blit(value_surf, (self.x + self.value_x, y))
