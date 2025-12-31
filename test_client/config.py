"""Configuration for the test client."""

# Server connection
SERVER_HOST = "127.0.0.1"
TCP_PORT = 9000
UDP_PORT = 9001

# Display
SCREEN_WIDTH = 750
SCREEN_HEIGHT = 550
GAME_AREA_WIDTH = 500
GAME_AREA_HEIGHT = 500
DEBUG_PANEL_WIDTH = 250

# Game
PLAYER_SIZE = 40
TICK_RATE = 60  # Game ticks per second
SNAPSHOT_RATE = 30  # Snapshots per second (HOST only)
MOVEMENT_SPEED = 200  # Pixels per second

# Colors (RGB)
COLOR_BACKGROUND = (20, 20, 30)
COLOR_GAME_AREA = (0, 0, 0)
COLOR_DEBUG_PANEL = (30, 30, 40)
COLOR_TEXT = (255, 255, 255)
COLOR_TEXT_DIM = (150, 150, 150)
COLOR_BUTTON = (60, 60, 80)
COLOR_BUTTON_HOVER = (80, 80, 100)
COLOR_INPUT = (50, 50, 70)
COLOR_INPUT_ACTIVE = (70, 70, 100)
COLOR_ERROR = (239, 68, 68)
COLOR_SUCCESS = (34, 197, 94)

# Player colors
COLOR_HOST = (34, 197, 94)      # Green
COLOR_LOCAL_BORDER = (255, 255, 255)  # White border for local player
PLAYER_COLORS = [
    (59, 130, 246),   # Blue
    (239, 68, 68),    # Red
    (234, 179, 8),    # Yellow
    (6, 182, 212),    # Cyan
    (168, 85, 247),   # Purple
    (236, 72, 153),   # Pink
    (249, 115, 22),   # Orange
]

# Network
HEARTBEAT_INTERVAL = 5.0
CONNECTION_TIMEOUT = 10.0
