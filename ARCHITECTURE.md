# Architecture Documentation

## System Overview

LedFX 3D Preview is a companion application that provides real-time 3D visualization of LED strips arranged in 3D space. It operates independently from LedFX core and communicates via standard APIs.

```
┌─────────────────────────────────────────────────────────────┐
│                        System Flow                          │
└─────────────────────────────────────────────────────────────┘

User defines geometry          LedFX generates effects
       │                              │
       ▼                              ▼
┌──────────────┐             ┌─────────────┐
│ geometry.py  │             │   LedFX     │
│  (Python)    │             │   Server    │
└──────┬───────┘             └──────┬──────┘
       │                            │
       │                            │ Color data
       ▼                            │ (REST/WS)
┌──────────────┐                    │
│  Geometry    │◄───────────────────┘
│   Engine     │
│ (interpolate)│
└──────┬───────┘
       │ LED positions
       │
       ▼
┌──────────────┐
│  led_server  │
│   (Flask)    │
└──────┬───────┘
       │ WebSocket
       ▼
┌──────────────┐
│   Browser    │
│  (Three.js)  │
└──────────────┘
       │
       ▼
   3D Preview
```

## Component Architecture

### 1. Geometry Engine (`geometry_engine.py`)

**Purpose:** Convert high-level edge definitions into precise LED positions.

**Input:**
```python
{
    "name": "Pyramid",
    "total_leds": 120,
    "edges": [
        {"start": [0,0,0], "end": [1,0,0], "leds": 30},
        # ... more edges
    ]
}
```

**Output:**
```python
# Numpy array of shape (120, 3) with xyz coordinates
[
    [0.0, 0.0, 0.0],
    [0.033, 0.0, 0.0],
    [0.066, 0.0, 0.0],
    # ... 120 positions total
]
```

**Key Functions:**
- `_interpolate_edge()`: Distributes LEDs evenly along a line segment
- `_validate()`: Ensures LED counts match and positions are valid
- `get_bounds()`: Calculates bounding box for camera positioning
- `get_center()`: Finds geometric center for camera focus

**Design Decisions:**
- Uses numpy for efficient vectorized operations
- Excludes end points to avoid duplicate LEDs at junctions
- Validates total LED count matches sum of edge counts
- Supports arbitrary 3D coordinates (no axis restrictions)

### 2. LedFX Client (`ledfx_client.py`)

**Purpose:** Interface with LedFX server to retrieve real-time color data.

**Connection Methods:**

1. **REST API Polling** (Current)
   - Polls `/api/devices` for device list
   - Fetches current colors (requires LedFX extension)
   - Simple, works with any LedFX version
   - 30-60 FPS achievable

2. **WebSocket Subscription** (Future)
   - Subscribe to frame stream: `ws://host:8888/api/websocket`
   - Real-time push notifications
   - Lower latency, more efficient
   - Requires LedFX v2.0.75+

3. **UDP Packet Mirror** (Future)
   - Intercept WLED UDP packets
   - Works with any output protocol
   - No LedFX modification needed
   - Requires network configuration

**Current Limitations:**
- LedFX's standard API doesn't expose current frame buffer
- Implementation currently falls back to demo mode
- Real integration requires one of:
  - Custom LedFX plugin to expose frames
  - WebSocket frame streaming (if LedFX supports it)
  - UDP packet sniffing

**Demo Mode:**
- Generates rainbow wave pattern
- Useful for development and testing
- No LedFX connection required

### 3. Web Server (`led_server.py`)

**Purpose:** Flask + SocketIO server that bridges backend and frontend.

**Endpoints:**

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/` | GET | Serve HTML frontend |
| `/api/geometry` | GET | Return LED positions and metadata |
| `/api/status` | GET | Server and connection status |
| WebSocket `/` | WS | Real-time frame streaming |

**WebSocket Events:**

| Event | Direction | Data | Purpose |
|-------|-----------|------|---------|
| `connect` | Client→Server | - | Client connects |
| `geometry` | Server→Client | Positions, bounds | Initial geometry |
| `frame` | Server→Client | Color array | Update LED colors |
| `disconnect` | Client→Server | - | Client disconnects |

**Frame Loop:**
```python
while True:
    colors = get_colors_from_ledfx()  # or demo
    socketio.emit('frame', {'colors': colors})
    sleep(1/fps)
```

**Threading Model:**
- Main thread: Flask HTTP server
- Background thread: Frame generation loop (SocketIO)
- Each client: Separate event handler thread

### 4. Frontend (`static/index.html`)

**Purpose:** Three.js-based 3D visualization with interactive camera.

**Libraries:**
- Three.js r160: 3D rendering
- OrbitControls: Camera manipulation
- Socket.IO: WebSocket client

**Scene Structure:**
```
Scene
├── Camera (PerspectiveCamera)
├── Lights
│   ├── AmbientLight (0.3 intensity)
│   └── PointLight (0.5 intensity)
├── Helpers
│   ├── AxesHelper (toggleable)
│   └── GridHelper (toggleable)
└── LEDs
    ├── LED[0] (SphereGeometry + MeshStandardMaterial)
    ├── LED[1]
    └── ... (one mesh per LED)
```

**Rendering Pipeline:**
1. Client connects to server via Socket.IO
2. Receives geometry data with LED positions
3. Creates Three.js mesh for each LED (sphere)
4. Positions meshes at interpolated coordinates
5. On each `frame` event:
   - Updates material.color for each LED
   - Updates material.emissive for glow effect
6. requestAnimationFrame() renders at 60 FPS

**Performance Optimizations:**
- Shared geometry (one SphereGeometry for all LEDs)
- Individual materials (for color changes)
- Frustum culling (automatic)
- LOD could be added for >1000 LEDs

### 5. Geometry Definitions (`geometries/*.py`)

**Purpose:** User-editable Python files defining LED strip layout.

**File Structure:**
```python
# imports (if needed for calculations)
import math

# Calculations (optional)
vertices = {...}

# Required: geometry dict
geometry = {
    "name": "Shape Name",
    "total_leds": 120,
    "edges": [
        {"start": [x,y,z], "end": [x,y,z], "leds": count},
        # ...
    ]
}
```

**Coordinate System:**
- Right-handed: +X right, +Y up, +Z forward
- Units are arbitrary (meters recommended)
- Origin (0,0,0) can be anywhere
- Camera auto-fits to bounding box

## Data Flow

### Startup Sequence

1. User runs: `python led_server.py --geometry pyramid`
2. Server loads `geometries/pyramid.py`
3. GeometryEngine interpolates LED positions
4. Server validates LED count
5. Server connects to LedFX (or uses demo mode)
6. Flask server starts on port 5000
7. Frame loop starts in background thread

### Runtime Frame Sequence

```
Time: T
├─ LedFX calculates effect frame
├─ led_server fetches/receives colors
├─ Frame loop emits WebSocket message
├─ Browser receives frame event
├─ Three.js updates LED materials
└─ Browser renders at next rAF (60 FPS)
```

**Latency Breakdown:**
- LedFX effect calculation: ~1-5ms
- Network transfer: ~0.5-2ms (local)
- WebSocket serialization: ~0.1ms
- Three.js material update: ~1-3ms
- Rendering: ~16ms (60 FPS)
- **Total: ~20-30ms (acceptable for visualization)**

### Color Data Format

**Wire format (WebSocket):**
```json
{
  "colors": [
    "#ff0000",  // LED 0: red
    "#00ff00",  // LED 1: green
    "#0000ff",  // LED 2: blue
    // ... 120 total
  ]
}
```

**Internal format (Python):**
```python
[(255, 0, 0), (0, 255, 0), (0, 0, 255), ...]  # RGB tuples
```

**Three.js format:**
```javascript
new THREE.Color("#ff0000")  // Parsed hex string
```

## Extension Points

### Adding New Geometries

1. Create `geometries/myshape.py`
2. Define `geometry` dict with edges
3. Run: `python led_server.py --geometry myshape`

**Example:**
```python
# geometries/custom.py
geometry = {
    "name": "My Custom Shape",
    "total_leds": 60,
    "edges": [
        {"start": [0,0,0], "end": [1,0,0], "leds": 20},
        {"start": [1,0,0], "end": [1,1,0], "leds": 20},
        {"start": [1,1,0], "end": [0,1,0], "leds": 20},
    ]
}
```

### Adding LedFX WebSocket Support

Modify `ledfx_client.py`:

```python
import websocket
import json

class LedFXWebSocketClient:
    def __init__(self, url):
        self.ws = websocket.WebSocketApp(
            url,
            on_message=self.on_message,
            on_error=self.on_error,
        )
        self.latest_colors = None
    
    def on_message(self, ws, message):
        data = json.loads(message)
        if data.get("event") == "frame":
            self.latest_colors = data.get("colors")
    
    def connect(self):
        # Subscribe to device frames
        self.ws.send(json.dumps({
            "event": "subscribe",
            "device_id": "my_device"
        }))
        self.ws.run_forever()
    
    def get_colors(self):
        return self.latest_colors
```

### Adding Multiple Geometries

Modify `led_server.py`:

```python
geometries = [
    ("pyramid", load_geometry_from_file("pyramid")),
    ("cube", load_geometry_from_file("cube")),
]

# Create separate LED sets in Three.js
# Associate each with a different LedFX device
```

### Adding Spatial Effects

Insert effect layer between LedFX and display:

```python
def apply_spatial_effect(colors, positions):
    """Modify colors based on 3D position."""
    for i, (color, pos) in enumerate(zip(colors, positions)):
        x, y, z = pos
        distance = math.sqrt(x**2 + y**2 + z**2)
        
        # Example: brightness based on distance
        brightness = 1.0 - (distance / max_distance)
        colors[i] = tuple(int(c * brightness) for c in color)
    
    return colors
```

### Adding LED Index Labels

Extend frontend (`index.html`):

```javascript
// Create text sprites for LED indices
function createLabels(positions) {
    positions.forEach((pos, idx) => {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        ctx.fillStyle = '#ffffff';
        ctx.font = '48px Arial';
        ctx.fillText(idx.toString(), 0, 48);
        
        const texture = new THREE.CanvasTexture(canvas);
        const material = new THREE.SpriteMaterial({ map: texture });
        const sprite = new THREE.Sprite(material);
        sprite.position.set(pos[0], pos[1], pos[2]);
        sprite.scale.set(0.1, 0.1, 1);
        scene.add(sprite);
        labels.push(sprite);
    });
}
```

## Performance Considerations

### Scalability

| LED Count | Performance | Notes |
|-----------|-------------|-------|
| < 300 | 60 FPS, smooth | Ideal |
| 300-600 | 60 FPS | May need LOD |
| 600-1000 | 30-60 FPS | Consider simplification |
| > 1000 | < 30 FPS | Use instancing or point clouds |

**Optimization Strategies:**
1. **Instanced Meshes**: Share geometry and materials
2. **Points**: Use THREE.Points instead of spheres
3. **LOD**: Simple shapes at distance, detailed when close
4. **Culling**: Don't update off-screen LEDs

### Network Bandwidth

**Per-frame data:**
- 300 LEDs × 7 bytes ("#RRGGBB") = 2.1 KB
- At 60 FPS: 126 KB/s
- At 30 FPS: 63 KB/s

**Optimizations:**
- Binary format (3 bytes per LED): 50% reduction
- Delta encoding (only changed LEDs): 70-90% reduction
- Compression: 30-50% reduction

## Troubleshooting

### LEDs in Wrong Order

**Problem:** LED positions don't match physical wiring.

**Solution:** Adjust edge sequence in geometry file:
```python
# Trace your physical LED strip path
edges = [
    {"start": A, "end": B, "leds": 20},  # First 20 LEDs
    {"start": B, "end": C, "leds": 20},  # Next 20 LEDs
    # ...
]
```

### Low Frame Rate

**Problem:** Preview stutters or lags.

**Solutions:**
1. Reduce `--fps` to 30
2. Simplify geometry (fewer edges)
3. Check browser console for errors
4. Disable other browser tabs

### Connection Issues

**Problem:** Can't connect to LedFX.

**Debug steps:**
1. Verify LedFX is running: `curl http://localhost:8888/api/info`
2. Check server logs: `--debug` flag
3. Test with `--demo` mode first
4. Verify firewall settings

### LED Count Mismatch

**Problem:** "Edge LED counts sum to X, but total_leds is Y"

**Solution:** Ensure edge `leds` values sum to `total_leds`:
```python
# Wrong:
total_leds: 120
edges: [{"leds": 30}, {"leds": 30}, {"leds": 30}]  # = 90

# Correct:
total_leds: 120
edges: [{"leds": 30}, {"leds": 30}, {"leds": 30}, {"leds": 30}]  # = 120
```

## Future Enhancements

### Planned Features

1. **Multiple Devices**
   - Support multiple LED strips simultaneously
   - Different geometries for each device
   - Synchronized or independent effects

2. **Recording/Playback**
   - Record effect sequences
   - Playback for testing
   - Export to video

3. **Spatial Audio Sync**
   - Position-based audio effects
   - 3D sound field visualization

4. **VR/AR Support**
   - View in VR headset
   - AR overlay on physical setup

5. **Collaborative Editing**
   - Real-time geometry editor in browser
   - Save custom shapes
   - Share configurations

### Integration Paths

**LedFX Plugin:**
```python
# As internal LedFX plugin
class Preview3DPlugin(Plugin):
    def render(self):
        # Access effect buffer directly
        colors = self.device.frame_buffer
        # Broadcast via WebSocket
        self.emit_frame(colors)
```

**Standalone Service:**
- Current approach
- Best for users who don't want to modify LedFX
- Can support multiple LedFX instances

**Desktop App:**
- Electron wrapper around web frontend
- Native window, better performance
- Offline installer

## Security Notes

- Server binds to `0.0.0.0` (all interfaces)
- No authentication by default
- Intended for local network use only
- For remote access, use SSH tunnel:
  ```bash
  ssh -L 5000:localhost:5000 user@remote-host
  ```

## License & Credits

MIT License

Built for the LedFX community as an independent companion tool.



