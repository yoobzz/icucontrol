"""
Octahedron Geometry
A double pyramid (two pyramids joined at their bases).
8 faces, 6 vertices, 12 edges.
"""

import math

# Octahedron has 6 vertices: 4 in a square around middle, 1 top, 1 bottom
size = 1.0

vertices = {
    # Middle square (at y=0)
    "m0": [size, 0, 0],      # Right
    "m1": [0, 0, size],      # Front
    "m2": [-size, 0, 0],     # Left
    "m3": [0, 0, -size],     # Back
    
    # Top and bottom vertices
    "top": [0, size, 0],
    "bottom": [0, -size, 0],
}

# LED distribution: 12 edges, 10 LEDs each = 120 LEDs total
geometry = {
    "name": "Octahedron",
    "total_leds": 120,
    "edges": [
        # Top pyramid edges (from middle square to top)
        {"start": vertices["m0"], "end": vertices["top"], "leds": 10},
        {"start": vertices["m1"], "end": vertices["top"], "leds": 10},
        {"start": vertices["m2"], "end": vertices["top"], "leds": 10},
        {"start": vertices["m3"], "end": vertices["top"], "leds": 10},
        
        # Bottom pyramid edges (from middle square to bottom)
        {"start": vertices["m0"], "end": vertices["bottom"], "leds": 10},
        {"start": vertices["m1"], "end": vertices["bottom"], "leds": 10},
        {"start": vertices["m2"], "end": vertices["bottom"], "leds": 10},
        {"start": vertices["m3"], "end": vertices["bottom"], "leds": 10},
        
        # Middle square edges
        {"start": vertices["m0"], "end": vertices["m1"], "leds": 10},
        {"start": vertices["m1"], "end": vertices["m2"], "leds": 10},
        {"start": vertices["m2"], "end": vertices["m3"], "leds": 10},
        {"start": vertices["m3"], "end": vertices["m0"], "leds": 10},
    ]
}



