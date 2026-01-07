"""
Cube Geometry
A standard cube with LEDs along all 12 edges.
"""

# Define cube vertices
size = 1.0
half = size / 2

# 8 vertices of cube
vertices = {
    "v0": [-half, -half, -half],  # Bottom back left
    "v1": [half, -half, -half],   # Bottom back right
    "v2": [half, -half, half],    # Bottom front right
    "v3": [-half, -half, half],   # Bottom front left
    "v4": [-half, half, -half],   # Top back left
    "v5": [half, half, -half],    # Top back right
    "v6": [half, half, half],     # Top front right
    "v7": [-half, half, half],    # Top front left
}

# Define LED strip path through cube edges
# 12 edges total, 20 LEDs per edge = 240 LEDs
geometry = {
    "name": "Cube",
    "total_leds": 240,
    "edges": [
        # Bottom face (4 edges)
        {"start": vertices["v0"], "end": vertices["v1"], "leds": 20},
        {"start": vertices["v1"], "end": vertices["v2"], "leds": 20},
        {"start": vertices["v2"], "end": vertices["v3"], "leds": 20},
        {"start": vertices["v3"], "end": vertices["v0"], "leds": 20},
        
        # Top face (4 edges)
        {"start": vertices["v4"], "end": vertices["v5"], "leds": 20},
        {"start": vertices["v5"], "end": vertices["v6"], "leds": 20},
        {"start": vertices["v6"], "end": vertices["v7"], "leds": 20},
        {"start": vertices["v7"], "end": vertices["v4"], "leds": 20},
        
        # Vertical edges (4 edges)
        {"start": vertices["v0"], "end": vertices["v4"], "leds": 20},
        {"start": vertices["v1"], "end": vertices["v5"], "leds": 20},
        {"start": vertices["v2"], "end": vertices["v6"], "leds": 20},
        {"start": vertices["v3"], "end": vertices["v7"], "leds": 20},
    ]
}

# Alternative wiring patterns:
# 
# Continuous path (spiral around cube):
# Start at v0, go around bottom, up one corner, around top, down remaining corners
#
# geometry_spiral = {
#     "name": "Cube Spiral",
#     "total_leds": 240,
#     "edges": [
#         # Go around bottom
#         {"start": vertices["v0"], "end": vertices["v1"], "leds": 20},
#         {"start": vertices["v1"], "end": vertices["v2"], "leds": 20},
#         {"start": vertices["v2"], "end": vertices["v3"], "leds": 20},
#         {"start": vertices["v3"], "end": vertices["v0"], "leds": 20},
#         # Up one corner
#         {"start": vertices["v0"], "end": vertices["v4"], "leds": 20},
#         # Around top
#         {"start": vertices["v4"], "end": vertices["v5"], "leds": 20},
#         {"start": vertices["v5"], "end": vertices["v6"], "leds": 20},
#         {"start": vertices["v6"], "end": vertices["v7"], "leds": 20},
#         {"start": vertices["v7"], "end": vertices["v4"], "leds": 20},
#         # Down remaining corners
#         {"start": vertices["v7"], "end": vertices["v3"], "leds": 20},
#         {"start": vertices["v2"], "end": vertices["v6"], "leds": 20},
#         {"start": vertices["v5"], "end": vertices["v1"], "leds": 20},
#     ]
# }



