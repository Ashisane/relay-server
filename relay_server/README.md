# Relay Server

A production-grade Python relay server for multiplayer football game with host-authoritative architecture.

## Architecture

```
                    ┌─────────────────────────────────────────┐
                    │           RELAY SERVER                   │
                    ├─────────────────────────────────────────┤
                    │  TCP :9000      UDP :9001    HTTP :8080 │
                    │  (Rooms)        (Game Data)  (Health)   │
                    └───────┬─────────────┬───────────┬───────┘
                            │             │           │
        ┌───────────────────┼─────────────┼───────────┘
        │                   │             │
   ┌────▼────┐         ┌────▼────┐   ┌────▼────┐
   │  HOST   │◄───────►│ REGULAR │   │ REGULAR │
   │ Client  │ snapshots│ Client 1│   │ Client 2│
   └────┬────┘         └────┬────┘   └────┬────┘
        │                   │             │
        │    ◄──── inputs ──┴─────────────┘
        │
   [Runs authoritative game simulation]
```

### Data Flow

1. **Room Management (TCP)**:
   - Clients connect via TCP for reliable control messages
   - HOST creates room, receives `room_id`
   - REGULAR clients join using `room_id`

2. **Game Data (UDP)**:
   - REGULAR clients send input packets → Relay → HOST
   - HOST sends state snapshots → Relay → all REGULAR clients

## Quick Start

### Prerequisites

- Python 3.11+
- Poetry

### Installation

```bash
cd relay_server

# Install Poetry (if not installed)
pip install poetry

# Install dependencies
poetry install

# Copy environment template
cp .env.example .env
```

### Running Locally

```bash
# Run the server
poetry run python -m relay_server.main

# Or use the script entry point
poetry run relay-server
```

### Verify Server is Running

```bash
# Check health endpoint
curl http://localhost:8080/health

# Expected response:
# {"status": "healthy", "uptime_seconds": 5.2, "rooms": 0, "clients": 0}

# Check metrics
curl http://localhost:8080/metrics
```

## Configuration

Configuration is loaded from environment variables. See `.env.example` for all options.

| Variable | Default | Description |
|----------|---------|-------------|
| `TCP_PORT` | 9000 | TCP port for room management |
| `UDP_PORT` | 9001 | UDP port for game data |
| `HTTP_PORT` | 8080 | HTTP port for health/metrics |
| `HEARTBEAT_INTERVAL` | 5.0 | Seconds between heartbeats |
| `HEARTBEAT_TIMEOUT` | 15.0 | Seconds before client disconnect |
| `MAX_PACKET_SIZE` | 65536 | Maximum packet size in bytes |
| `RATE_LIMIT_PPS` | 100 | Max packets per second per client |
| `ROOM_TIMEOUT` | 1800 | Room inactivity timeout (seconds) |
| `MAX_PLAYERS_PER_ROOM` | 10 | Maximum players per room |
| `LOG_LEVEL` | INFO | Logging level |

## Docker Deployment

```bash
# Build image
docker build -t relay-server .

# Run container
docker run -p 9000:9000 -p 9001:9001/udp -p 8080:8080 relay-server
```

### Google Cloud Run (with TCP/UDP support)

Note: Cloud Run natively supports HTTP only. For TCP/UDP, use:
- **Google Compute Engine (GCE)** with container-optimized OS
- **Google Kubernetes Engine (GKE)** with NodePort/LoadBalancer services

Example GCE deployment:
```bash
# Create VM with container
gcloud compute instances create-with-container relay-server \
  --container-image=gcr.io/YOUR_PROJECT/relay-server:latest \
  --machine-type=e2-small \
  --tags=relay-server

# Allow traffic
gcloud compute firewall-rules create allow-relay-server \
  --allow=tcp:9000,udp:9001,tcp:8080 \
  --target-tags=relay-server
```

## Protocol Specification

### TCP Packets (MessagePack encoded, length-prefixed)

| Type | Direction | Fields |
|------|-----------|--------|
| CreateRoomRequest (1) | Client→Server | `client_id`, `player_name` |
| CreateRoomResponse (2) | Server→Client | `success`, `room_id`, `error?` |
| JoinRoomRequest (3) | Client→Server | `room_id`, `client_id`, `player_name` |
| JoinRoomResponse (4) | Server→Client | `success`, `is_host`, `players[]`, `error?` |
| LeaveRoomRequest (5) | Client→Server | `room_id`, `client_id` |
| RoomClosed (6) | Server→Client | `room_id`, `reason` |
| PlayerJoined (7) | Server→Client | `player_id`, `player_name` |
| PlayerLeft (8) | Server→Client | `player_id` |
| Heartbeat (9) | Bidirectional | `timestamp` |

### UDP Packets (MessagePack encoded)

| Type | Direction | Fields |
|------|-----------|--------|
| UDPRegister (102) | Client→Server | `client_id`, `room_id`, `seq_num` |
| InputPacket (100) | REGULAR→HOST | `client_id`, `room_id`, `tick`, `seq_num`, `inputs{}` |
| StateSnapshot (101) | HOST→REGULARs | `room_id`, `tick`, `seq_num`, `players[]`, `ball{}` |

### C# Client Integration

Use [MessagePack-CSharp](https://github.com/neuecc/MessagePack-CSharp) for serialization:

```csharp
// Install: dotnet add package MessagePack

[MessagePackObject]
public class InputPacket
{
    [Key("packet_type")] public int PacketType => 100;
    [Key("seq_num")] public int SeqNum { get; set; }
    [Key("timestamp")] public double Timestamp { get; set; }
    [Key("tick")] public int Tick { get; set; }
    [Key("client_id")] public string ClientId { get; set; }
    [Key("room_id")] public string RoomId { get; set; }
    [Key("inputs")] public Dictionary<string, object> Inputs { get; set; }
}
```

## Testing

```bash
# Run all tests
poetry run pytest

# With coverage
poetry run pytest --cov=relay_server

# Specific test file
poetry run pytest tests/test_room_manager.py -v
```

## Project Structure

```
relay_server/
├── src/relay_server/
│   ├── __init__.py
│   ├── main.py              # Entry point
│   ├── config.py            # Configuration
│   ├── room_manager.py      # Room lifecycle
│   ├── heartbeat.py         # Connection health
│   ├── metrics.py           # Metrics & HTTP endpoints
│   ├── models/
│   │   ├── client.py        # Client dataclass
│   │   ├── room.py          # Room dataclass
│   │   └── packets.py       # Packet definitions
│   ├── network/
│   │   ├── tcp_server.py    # TCP protocol
│   │   └── udp_server.py    # UDP protocol
│   └── validation/
│       ├── packet_validator.py  # Packet sanity
│       └── state_validator.py   # State bounds
├── tests/
├── pyproject.toml
├── Dockerfile
└── README.md
```

## Monitoring

### Health Check
```
GET /health
```
Response: `{"status": "healthy", "uptime_seconds": N, "rooms": N, "clients": N}`

### Metrics
```
GET /metrics
```
Returns detailed metrics: connections, packets, bandwidth, dropped packets, etc.

## Trade-offs & Future Work

| Decision | Rationale | Future |
|----------|-----------|--------|
| In-memory rooms | Simple for single-server MVP | Add Redis for horizontal scaling |
| No host migration | Complex for MVP | Implement host promotion protocol |
| MessagePack | Good balance of speed/size | Consider Protobuf for schema evolution |
| asyncio | Built-in, lightweight | Consider uvloop for performance |
