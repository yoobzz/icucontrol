"""
Star / Pentagram Geometry
5-pointed star in 3D space.
"""

import math

# Create 5-pointed star with outer and inner radius
outer_radius = 1.0
inner_radius = 0.4
height = 0.0  # Flat star on ground plane

# Calculate 5 outer points and 5 inner points
points_outer = []
points_inner = []

for i in range(5):
    # Outer points
    angle_outer = (i * 2 * math.pi / 5) - math.pi / 2  # Start at top
    x_outer = math.cos(angle_outer) * outer_radius
    z_outer = math.sin(angle_outer) * outer_radius
    points_outer.append([x_outer, height, z_outer])
    
    # Inner points (offset by half step)
    angle_inner = ((i + 0.5) * 2 * math.pi / 5) - math.pi / 2
    x_inner = math.cos(angle_inner) * inner_radius
    z_inner = math.sin(angle_inner) * inner_radius
    points_inner.append([x_inner, height, z_inner])

# Create edges that form star pattern
# Pattern: outer -> inner -> outer -> inner ... creating star points
edges = []

for i in range(5):
    next_i = (i + 1) % 5
    
    # From outer point to next inner point (star edge)
    edges.append({
        "start": points_outer[i],
        "end": points_inner[i],
        "leds": 12
    })
    
    # From inner point to next outer point (star edge)
    edges.append({
        "start": points_inner[i],
        "end": points_outer[next_i],
        "leds": 12
    })

geometry = {
    "name": "5-Pointed Star",
    "total_leds": 120,
    "edges": edges
}

# 3D star variation (with height):
# Add vertical edges to create a 3D star tower
#
# for i in range(5):
#     edges.append({
#         "start": points_outer[i],
#         "end": [points_outer[i][0], 1.0, points_outer[i][2]],
#         "leds": 10
#     })



