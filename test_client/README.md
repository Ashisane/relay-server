# Pygame Multiplayer Test Client

A pygame-based test client to validate the relay server networking layer.

## Quick Start

### Prerequisites
- Python 3.10+
- Relay server running (see `relay_server/`)

### Setup

```bash
cd test_client
pip install -r requirements.txt
```

### Running

```bash
# Terminal 1: Start relay server
cd relay_server
poetry run python -m relay_server.main

# Terminal 2+: Start test clients
cd test_client
python run_client.py
```

## How to Test

### Single Player (HOST)
1. Run client
2. Enter username
3. Click "Create Room"
4. Move with WASD or Arrow keys

### Multiplayer
1. First player: Create room → note Room ID
2. Other players: Enter Room ID → Click "Join"
3. All players should see each other as colored squares

### Player Colors
- **HOST**: Green square
- **REGULAR**: Blue, Red, Yellow, Cyan, Purple, etc.
- **Local Player**: White border indicator

## Controls

| Key | Action |
|-----|--------|
| WASD / Arrows | Move |
| ESC | Leave room |

## Debug Panel

Right side panel shows:
- Connection status
- Room ID and role
- Player count
- Network packet stats
- FPS and tick count

## Troubleshooting

| Issue | Solution |
|-------|----------|
| "Connection timeout" | Ensure relay server is running on localhost:9000 |
| "Room not found" | Check Room ID is correct (8 uppercase characters) |
| Players not syncing | Check UDP port 9001 is not blocked |
| Jerky movement | Network latency - interpolation smooths it |

## Architecture

```
test_client/
├── config.py          # Settings
├── main.py            # Game loop
├── run_client.py      # Entry point
├── game/
│   ├── player.py      # Player entity
│   └── state.py       # Game state
├── network/
│   ├── packets.py     # Serialization
│   ├── tcp_client.py  # Room management
│   └── udp_client.py  # Game data
└── ui/
    ├── menu.py        # Menu screens
    ├── game_screen.py # Game rendering
    └── debug_panel.py # Stats display
```
