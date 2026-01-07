"""
Twoja piramida - 98 LEDs (zaktualizowana)
Dopasowana do konfiguracji WLED:
- Segment 0: LEDs 0-31 (32 LEDs) - v0 → apex (od wierzchołka podstawy przez krawędź do apex)
- Segment 1: LEDs 32-64 (33 LEDs) - apex → v1 → mid_v1_v2 (REVERSED w WLED)
- Segment 2: LEDs 65-97 (33 LEDs) - v2 → mid_v2_v0 → apex (normalny kierunek)
"""

import math
import numpy as np

# Wierzchołki piramidy (tetrahedron)
v0 = np.array([0, 0, 0])                    # Wierzchołek podstawy 1
v1 = np.array([1, 0, 0])                    # Wierzchołek podstawy 2
v2 = np.array([0.5, 0, 0.866])              # Wierzchołek podstawy 3
apex = np.array([0.5, 1.2, 0.433])          # Wierzchołek góry

# Środki krawędzi podstawy
mid_v0_v1 = (v0 + v1) / 2                   # Środek krawędzi v0-v1
mid_v1_v2 = (v1 + v2) / 2                   # Środek krawędzi v1-v2
mid_v2_v0 = (v2 + v0) / 2                   # Środek krawędzi v2-v0


def interpolate_along_polyline(points, num_leds):
    """
    Interpoluj LEDy równomiernie wzdłuż łamanej linii (polyline).
    """
    # Oblicz długości odcinków
    segment_lengths = []
    for i in range(len(points) - 1):
        length = np.linalg.norm(points[i+1] - points[i])
        segment_lengths.append(length)
    
    total_length = sum(segment_lengths)
    
    # Rozmieść LEDy równomiernie
    led_positions = []
    
    for i in range(num_leds):
        t = (i / num_leds) * total_length
        
        accumulated_length = 0
        for seg_idx, seg_length in enumerate(segment_lengths):
            if t <= accumulated_length + seg_length:
                t_in_segment = (t - accumulated_length) / seg_length
                
                p_start = points[seg_idx]
                p_end = points[seg_idx + 1]
                position = p_start + t_in_segment * (p_end - p_start)
                
                led_positions.append(position.tolist())
                break
            
            accumulated_length += seg_length
    
    return led_positions


# SEGMENT 0: v0 → apex (32 LEDs) - LEDs 0-31 w WLED
# Od wierzchołka podstawy 1 przez krawędź boczną do apex
segment0_points = [v0, apex]
segment0_positions = interpolate_along_polyline(segment0_points, 32)

# SEGMENT 1: apex → v1 → mid_v1_v2 (33 LEDs) - LEDs 32-64 w WLED
# Od apex przez wierzchołek podstawy 2 (v1) do połowy krawędzi między v1 a v2
# REVERSE w WLED!
segment1_points = [apex, v1, mid_v1_v2]
segment1_positions = interpolate_along_polyline(segment1_points, 33)

# SEGMENT 2: mid_v1_v2 → v2 → apex (33 LEDs) - LEDs 65-97 w WLED
# Od połowy krawędzi między v1 a v2 przez wierzchołek podstawy 3 (v2) do apex
# Normalny kierunek (jak segment 0)
segment2_points = [mid_v1_v2, v2, apex]
segment2_positions = interpolate_along_polyline(segment2_points, 33)

# Połącz wszystkie pozycje
all_positions = segment0_positions + segment1_positions + segment2_positions

print(f"DEBUG: Segment 0: {len(segment0_positions)} LEDs")
print(f"DEBUG: Segment 1: {len(segment1_positions)} LEDs")
print(f"DEBUG: Segment 2: {len(segment2_positions)} LEDs")
print(f"DEBUG: Total: {len(all_positions)} LEDs")


# Własna implementacja GeometryEngine
class CustomGeometryEngine:
    def __init__(self):
        self.name = "Moja Piramida 98 LEDs"
        self.total_leds = 98
        self.led_positions = np.array(all_positions, dtype=np.float32)
        self.edge_defs = []
    
    def get_positions(self):
        return self.led_positions
    
    def get_positions_list(self):
        return [tuple(float(x) for x in pos) for pos in self.led_positions]
    
    def get_bounds(self):
        if len(self.led_positions) == 0:
            return {'x': (0, 0), 'y': (0, 0), 'z': (0, 0)}
        
        mins = self.led_positions.min(axis=0)
        maxs = self.led_positions.max(axis=0)
        
        return {
            'x': (float(mins[0]), float(maxs[0])),
            'y': (float(mins[1]), float(maxs[1])),
            'z': (float(mins[2]), float(maxs[2])),
        }
    
    def get_center(self):
        if len(self.led_positions) == 0:
            return (0.0, 0.0, 0.0)
        center = self.led_positions.mean(axis=0)
        return tuple(float(x) for x in center)
    
    def get_info(self):
        return {
            "name": self.name,
            "total_leds": self.total_leds,
            "edge_count": 0,
            "bounds": self.get_bounds(),
            "center": self.get_center(),
        }


# Export custom engine
__custom_engine__ = CustomGeometryEngine()

# Dla kompatybilności
geometry = {
    "name": "Moja Piramida 98 LEDs",
    "total_leds": 98,
    "edges": [{"start": [0,0,0], "end": [0,0,0], "leds": 98}]
}

"""
MAPOWANIE DO WLED:
==================
WLED Segment 0 (0-31):   32 LEDs → v0 → apex
                         (od wierzchołka podstawy 1 przez krawędź boczną do apex)

WLED Segment 1 (32-64):  33 LEDs → apex → v1 → mid_v1_v2 (REVERSE w WLED!)
                          (od apex przez wierzchołek podstawy 2 do połowy krawędzi v1-v2)

WLED Segment 2 (65-97):  33 LEDs → mid_v1_v2 → v2 → apex
                          (od połowy krawędzi v1-v2 przez wierzchołek podstawy 3 (v2) do apex)

Total: 32 + 33 + 33 = 98 LEDs
"""
