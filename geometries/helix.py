"""
Helix / Spiral Geometry
A helical spiral structure, like a spring or DNA strand.
"""

import math

def generate_helix_geometry(
    turns=4,
    leds_per_turn=30,
    radius=0.5,
    height=2.0,
    segments_per_turn=30
):
    """
    Generate a helix geometry programmatically.
    
    Args:
        turns: Number of complete rotations
        leds_per_turn: LEDs per complete turn
        radius: Radius of helix
        height: Total height of helix
        segments_per_turn: Number of edge segments per turn
    
    Returns:
        Geometry definition dict
    """
    total_leds = turns * leds_per_turn
    total_segments = turns * segments_per_turn
    leds_per_segment = leds_per_turn // segments_per_turn
    
    edges = []
    
    for i in range(total_segments):
        # Current angle and height
        t = i / total_segments
        angle = t * turns * 2 * math.pi
        y = t * height
        x = math.cos(angle) * radius
        z = math.sin(angle) * radius
        
        # Next angle and height
        t_next = (i + 1) / total_segments
        angle_next = t_next * turns * 2 * math.pi
        y_next = t_next * height
        x_next = math.cos(angle_next) * radius
        z_next = math.sin(angle_next) * radius
        
        edges.append({
            "start": [x, y, z],
            "end": [x_next, y_next, z_next],
            "leds": leds_per_segment
        })
    
    return {
        "name": f"Helix ({turns} turns)",
        "total_leds": total_leds,
        "edges": edges
    }


# Default helix geometry
geometry = generate_helix_geometry(
    turns=4,
    leds_per_turn=30,
    radius=0.5,
    height=2.0,
    segments_per_turn=30
)

# Alternative configurations:
#
# Tight helix (many turns):
# geometry = generate_helix_geometry(turns=8, leds_per_turn=15, radius=0.3, height=2.0)
#
# Wide helix (large radius):
# geometry = generate_helix_geometry(turns=3, leds_per_turn=40, radius=1.0, height=2.0)
#
# DNA double helix (create two offset helices):
# geometry_dna = {
#     "name": "DNA Double Helix",
#     "total_leds": 240,
#     "edges": [
#         # Helix 1
#         *generate_helix_geometry(turns=4, leds_per_turn=30, radius=0.5, height=2.0)["edges"][:60],
#         # Helix 2 (offset by 180 degrees)
#         *[{
#             "start": [e["start"][0], e["start"][1], e["start"][2]],
#             "end": [e["end"][0], e["end"][1], e["end"][2]],
#             "leds": e["leds"]
#         } for e in generate_helix_geometry(turns=4, leds_per_turn=30, radius=0.5, height=2.0)["edges"][:60]]
#     ]
# }



