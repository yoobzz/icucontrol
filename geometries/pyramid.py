"""
Pyramid / Tetrahedron Geometry
A simple 3D pyramid with triangular base and apex.
"""

import math

# Define the pyramid geometry
# Base is an equilateral triangle on the ground (y=0)
# Apex is centered above the base

# Calculate positions for equilateral triangle
base_radius = 1.0
height = 1.2

# Base vertices (equilateral triangle)
v0 = [0, 0, 0]  # First base vertex
v1 = [base_radius, 0, 0]  # Second base vertex
v2 = [base_radius * 0.5, 0, base_radius * math.sqrt(3) / 2]  # Third base vertex

# Apex vertex (centered above base)
base_center_x = (v0[0] + v1[0] + v2[0]) / 3
base_center_z = (v0[2] + v1[2] + v2[2]) / 3
apex = [base_center_x, height, base_center_z]

# Define LED strip path through edges
# Total: 120 LEDs distributed across edges
geometry = {
    "name": "Tetrahedron Pyramid",
    "total_leds": 120,
    "edges": [
        # Base triangle (3 edges, 30 LEDs each)
        {"start": v0, "end": v1, "leds": 30},
        {"start": v1, "end": v2, "leds": 30},
        {"start": v2, "end": v0, "leds": 30},
        
        # Edges from base to apex (3 edges, 10 LEDs each)
        {"start": v0, "end": apex, "leds": 10},
        {"start": v1, "end": apex, "leds": 10},
        {"start": v2, "end": apex, "leds": 10},
    ]
}

# Notes for customization:
# - Adjust base_radius to make pyramid wider/narrower
# - Adjust height to make pyramid taller/shorter
# - Change LED distribution across edges by modifying "leds" values
# - Add more edges to create different patterns
# - LEDs are interpolated evenly along each edge



