"""Game screen rendering."""

import pygame
from typing import Optional, Callable
from game.state import GameState
import config


class GameScreen:
    """
    Game screen for rendering the game world and players.
    """
    
    def __init__(self):
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 20)
        
        # Leave button
        self.leave_button_rect = pygame.Rect(10, 10, 100, 35)
        self.leave_hovered = False
        
        # Callback
        self.on_leave: Optional[Callable] = None
    
    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle input events."""
        if event.type == pygame.MOUSEMOTION:
            self.leave_hovered = self.leave_button_rect.collidepoint(event.pos)
        
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.leave_button_rect.collidepoint(event.pos) and self.on_leave:
                self.on_leave()
    
    def draw(self, screen: pygame.Surface, game_state: GameState) -> None:
        """
        Draw the game world.
        
        Args:
            screen: Pygame surface
            game_state: Current game state
        """
        # Clear with background
        screen.fill(config.COLOR_BACKGROUND)
        
        # Draw game area background
        game_rect = pygame.Rect(0, 0, config.GAME_AREA_WIDTH, config.GAME_AREA_HEIGHT)
        pygame.draw.rect(screen, config.COLOR_GAME_AREA, game_rect)
        
        # Draw grid for reference
        self._draw_grid(screen)
        
        # Draw all players
        for player in game_state.players.values():
            self._draw_player(screen, player)
        
        # Draw leave button
        self._draw_leave_button(screen)
        
        # Draw room info
        self._draw_room_info(screen, game_state)
    
    def _draw_grid(self, screen: pygame.Surface) -> None:
        """Draw a subtle grid for reference."""
        grid_color = (30, 30, 40)
        grid_spacing = 50
        
        for x in range(0, config.GAME_AREA_WIDTH + 1, grid_spacing):
            pygame.draw.line(screen, grid_color, (x, 0), (x, config.GAME_AREA_HEIGHT))
        
        for y in range(0, config.GAME_AREA_HEIGHT + 1, grid_spacing):
            pygame.draw.line(screen, grid_color, (0, y), (config.GAME_AREA_WIDTH, y))
    
    def _draw_player(self, screen: pygame.Surface, player) -> None:
        """Draw a single player."""
        rect = player.get_render_rect()
        
        # Draw player square
        pygame.draw.rect(screen, player.color, rect, border_radius=4)
        
        # Draw border for local player
        if player.is_local:
            border_rect = pygame.Rect(rect[0] - 2, rect[1] - 2, rect[2] + 4, rect[3] + 4)
            pygame.draw.rect(screen, config.COLOR_LOCAL_BORDER, border_rect, 3, border_radius=6)
        
        # Draw HOST indicator
        if player.is_host:
            crown_text = "⬢"  # Simple indicator
            crown = self.small_font.render("HOST", True, (255, 255, 200))
            crown_rect = crown.get_rect(centerx=rect[0] + rect[2] // 2, bottom=rect[1] - 18)
            screen.blit(crown, crown_rect)
        
        # Draw name above player
        name = self.small_font.render(player.name, True, config.COLOR_TEXT)
        name_rect = name.get_rect(centerx=rect[0] + rect[2] // 2, bottom=rect[1] - 4)
        screen.blit(name, name_rect)
    
    def _draw_leave_button(self, screen: pygame.Surface) -> None:
        """Draw the leave room button."""
        color = config.COLOR_BUTTON_HOVER if self.leave_hovered else config.COLOR_BUTTON
        pygame.draw.rect(screen, color, self.leave_button_rect, border_radius=6)
        pygame.draw.rect(screen, config.COLOR_TEXT_DIM, self.leave_button_rect, 2, border_radius=6)
        
        text = self.font.render("Leave", True, config.COLOR_TEXT)
        text_rect = text.get_rect(center=self.leave_button_rect.center)
        screen.blit(text, text_rect)
    
    def _draw_room_info(self, screen: pygame.Surface, game_state: GameState) -> None:
        """Draw room info at top of game area."""
        if game_state.room_id:
            room_text = f"Room: {game_state.room_id}"
            role_text = "HOST" if game_state.is_host else "PLAYER"
            
            room_surf = self.font.render(room_text, True, config.COLOR_TEXT)
            role_surf = self.font.render(role_text, True, config.COLOR_SUCCESS if game_state.is_host else config.COLOR_TEXT_DIM)
            
            screen.blit(room_surf, (config.GAME_AREA_WIDTH // 2 - room_surf.get_width() // 2, 15))
            screen.blit(role_surf, (config.GAME_AREA_WIDTH - role_surf.get_width() - 15, 15))
