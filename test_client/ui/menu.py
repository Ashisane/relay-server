"""Menu screens for username, room creation/joining."""

import pygame
from enum import Enum, auto
from typing import Optional, Tuple, Callable
import config


class MenuState(Enum):
    """Menu screen states."""
    USERNAME = auto()
    LOBBY = auto()
    CONNECTING = auto()
    ERROR = auto()


class Button:
    """Simple button component."""
    
    def __init__(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        text: str,
        callback: Optional[Callable] = None,
    ):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = text
        self.callback = callback
        self.hovered = False
        self.enabled = True
    
    def draw(self, screen: pygame.Surface, font: pygame.font.Font) -> None:
        """Draw the button."""
        if not self.enabled:
            color = (50, 50, 50)
        elif self.hovered:
            color = config.COLOR_BUTTON_HOVER
        else:
            color = config.COLOR_BUTTON
        
        pygame.draw.rect(screen, color, self.rect, border_radius=8)
        pygame.draw.rect(screen, config.COLOR_TEXT_DIM, self.rect, 2, border_radius=8)
        
        text_surface = font.render(self.text, True, config.COLOR_TEXT)
        text_rect = text_surface.get_rect(center=self.rect.center)
        screen.blit(text_surface, text_rect)
    
    def handle_event(self, event: pygame.event.Event) -> bool:
        """Handle mouse event. Returns True if clicked."""
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos) and self.enabled
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos) and self.enabled and self.callback:
                self.callback()
                return True
        return False


class TextInput:
    """Simple text input component."""
    
    def __init__(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        placeholder: str = "",
        max_length: int = 32,
    ):
        self.rect = pygame.Rect(x, y, width, height)
        self.text = ""
        self.placeholder = placeholder
        self.max_length = max_length
        self.active = False
        self.cursor_visible = True
        self.cursor_timer = 0
    
    def draw(self, screen: pygame.Surface, font: pygame.font.Font) -> None:
        """Draw the text input."""
        color = config.COLOR_INPUT_ACTIVE if self.active else config.COLOR_INPUT
        pygame.draw.rect(screen, color, self.rect, border_radius=6)
        pygame.draw.rect(screen, config.COLOR_TEXT_DIM, self.rect, 2, border_radius=6)
        
        # Display text or placeholder
        if self.text:
            text_surface = font.render(self.text, True, config.COLOR_TEXT)
        else:
            text_surface = font.render(self.placeholder, True, config.COLOR_TEXT_DIM)
        
        # Position text with padding
        text_rect = text_surface.get_rect(midleft=(self.rect.left + 10, self.rect.centery))
        screen.blit(text_surface, text_rect)
        
        # Draw cursor
        if self.active and self.cursor_visible:
            cursor_x = text_rect.right + 2
            pygame.draw.line(
                screen,
                config.COLOR_TEXT,
                (cursor_x, self.rect.top + 8),
                (cursor_x, self.rect.bottom - 8),
                2,
            )
    
    def update(self, dt: float) -> None:
        """Update cursor blink."""
        self.cursor_timer += dt
        if self.cursor_timer >= 0.5:
            self.cursor_visible = not self.cursor_visible
            self.cursor_timer = 0
    
    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle input events."""
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.active = self.rect.collidepoint(event.pos)
            self.cursor_visible = True
            self.cursor_timer = 0
        
        elif event.type == pygame.KEYDOWN and self.active:
            if event.key == pygame.K_BACKSPACE:
                self.text = self.text[:-1]
            elif event.key == pygame.K_RETURN:
                self.active = False
            elif len(self.text) < self.max_length:
                if event.unicode.isprintable() and event.unicode:
                    self.text += event.unicode


class MenuScreen:
    """
    Menu screen for username input and room management.
    """
    
    def __init__(self):
        self.state = MenuState.USERNAME
        self.error_message = ""
        
        # Fonts
        self.title_font = pygame.font.Font(None, 48)
        self.font = pygame.font.Font(None, 32)
        self.small_font = pygame.font.Font(None, 24)
        
        # Screen center
        center_x = config.SCREEN_WIDTH // 2
        center_y = config.SCREEN_HEIGHT // 2
        
        # Username screen
        self.username_input = TextInput(
            center_x - 150, center_y - 20, 300, 50,
            placeholder="Enter username",
            max_length=16,
        )
        self.continue_button = Button(
            center_x - 100, center_y + 60, 200, 50,
            "Continue",
        )
        
        # Lobby screen
        self.create_room_button = Button(
            center_x - 150, center_y - 60, 300, 50,
            "Create Room",
        )
        self.room_id_input = TextInput(
            center_x - 150, center_y + 20, 200, 50,
            placeholder="Room ID",
            max_length=8,
        )
        self.join_room_button = Button(
            center_x + 60, center_y + 20, 90, 50,
            "Join",
        )
        self.back_button = Button(
            center_x - 100, center_y + 100, 200, 50,
            "Back",
        )
        
        # Callbacks (set by main)
        self.on_create_room: Optional[Callable] = None
        self.on_join_room: Optional[Callable[[str], None]] = None
        
        # Setup callbacks
        self.continue_button.callback = self._on_continue
        self.create_room_button.callback = self._on_create_room
        self.join_room_button.callback = self._on_join_room
        self.back_button.callback = self._on_back
    
    def get_username(self) -> str:
        """Get the entered username."""
        return self.username_input.text.strip() or "Player"
    
    def get_room_id(self) -> str:
        """Get the entered room ID."""
        return self.room_id_input.text.strip().upper()
    
    def show_error(self, message: str) -> None:
        """Show an error message."""
        self.error_message = message
        self.state = MenuState.ERROR
    
    def show_connecting(self) -> None:
        """Show connecting state."""
        self.error_message = ""
        self.state = MenuState.CONNECTING
    
    def show_lobby(self) -> None:
        """Show lobby after connection."""
        self.state = MenuState.LOBBY
    
    def reset(self) -> None:
        """Reset to initial state."""
        self.state = MenuState.USERNAME
        self.error_message = ""
        self.room_id_input.text = ""
    
    def _on_continue(self) -> None:
        """Handle continue button click."""
        if self.username_input.text.strip():
            self.state = MenuState.LOBBY
    
    def _on_create_room(self) -> None:
        """Handle create room button click."""
        if self.on_create_room:
            self.show_connecting()
            self.on_create_room()
    
    def _on_join_room(self) -> None:
        """Handle join room button click."""
        room_id = self.get_room_id()
        if room_id and self.on_join_room:
            self.show_connecting()
            self.on_join_room(room_id)
    
    def _on_back(self) -> None:
        """Handle back button click."""
        if self.state == MenuState.ERROR:
            self.state = MenuState.LOBBY
            self.error_message = ""
        elif self.state == MenuState.LOBBY:
            self.state = MenuState.USERNAME
    
    def update(self, dt: float) -> None:
        """Update menu state."""
        if self.state == MenuState.USERNAME:
            self.username_input.update(dt)
        elif self.state == MenuState.LOBBY:
            self.room_id_input.update(dt)
    
    def handle_event(self, event: pygame.event.Event) -> None:
        """Handle input events."""
        if self.state == MenuState.USERNAME:
            self.username_input.handle_event(event)
            self.continue_button.handle_event(event)
            # Enable continue only if username entered
            self.continue_button.enabled = bool(self.username_input.text.strip())
        
        elif self.state == MenuState.LOBBY:
            self.room_id_input.handle_event(event)
            self.create_room_button.handle_event(event)
            self.join_room_button.handle_event(event)
            self.back_button.handle_event(event)
            # Enable join only if room ID entered
            self.join_room_button.enabled = bool(self.room_id_input.text.strip())
        
        elif self.state == MenuState.ERROR:
            self.back_button.handle_event(event)
    
    def draw(self, screen: pygame.Surface) -> None:
        """Draw the menu screen."""
        screen.fill(config.COLOR_BACKGROUND)
        center_x = config.SCREEN_WIDTH // 2
        
        if self.state == MenuState.USERNAME:
            # Title
            title = self.title_font.render("Multiplayer Test Client", True, config.COLOR_TEXT)
            screen.blit(title, title.get_rect(centerx=center_x, centery=150))
            
            # Username label
            label = self.font.render("Enter your name:", True, config.COLOR_TEXT_DIM)
            screen.blit(label, label.get_rect(centerx=center_x, centery=210))
            
            # Input and button
            self.username_input.draw(screen, self.font)
            self.continue_button.draw(screen, self.font)
        
        elif self.state == MenuState.LOBBY:
            # Title
            title = self.title_font.render(f"Welcome, {self.get_username()}!", True, config.COLOR_TEXT)
            screen.blit(title, title.get_rect(centerx=center_x, centery=150))
            
            # Buttons
            self.create_room_button.draw(screen, self.font)
            
            # Join section
            or_label = self.small_font.render("- or join existing room -", True, config.COLOR_TEXT_DIM)
            screen.blit(or_label, or_label.get_rect(centerx=center_x, centery=center_x // 2 + 90))
            
            self.room_id_input.draw(screen, self.font)
            self.join_room_button.draw(screen, self.font)
            self.back_button.draw(screen, self.font)
        
        elif self.state == MenuState.CONNECTING:
            # Connecting message
            text = self.font.render("Connecting...", True, config.COLOR_TEXT)
            screen.blit(text, text.get_rect(centerx=center_x, centery=config.SCREEN_HEIGHT // 2))
        
        elif self.state == MenuState.ERROR:
            # Error message
            title = self.title_font.render("Error", True, config.COLOR_ERROR)
            screen.blit(title, title.get_rect(centerx=center_x, centery=200))
            
            error = self.font.render(self.error_message, True, config.COLOR_TEXT)
            screen.blit(error, error.get_rect(centerx=center_x, centery=280))
            
            self.back_button.draw(screen, self.font)
