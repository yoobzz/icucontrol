"""
Geometry Engine for LedFX 3D Preview
Handles LED position interpolation along defined edges in 3D space.
"""

import numpy as np
from typing import List, Dict, Tuple


class GeometryEngine:
    """
    Converts high-level edge definitions into precise LED positions.
    
    Input: List of edges with start/end points and LED counts
    Output: Ordered list of (x, y, z) positions for each LED
    """
    
    def __init__(self, geometry_def: Dict):
        """
        Initialize geometry from definition.
        
        Args:
            geometry_def: Dict with keys:
                - name: str
                - total_leds: int
                - edges: List[Dict] with start, end, leds
        """
        self.name = geometry_def.get("name", "Unnamed")
        self.total_leds = geometry_def["total_leds"]
        self.edge_defs = geometry_def["edges"]
        
        # Calculate LED positions
        self.led_positions = self._interpolate_all_edges()
        self._validate()
    
    def _interpolate_all_edges(self) -> np.ndarray:
        """
        Interpolate LED positions along all edges in order.
        
        Returns:
            np.ndarray of shape (total_leds, 3) with xyz positions
        """
        all_positions = []
        
        for edge_idx, edge in enumerate(self.edge_defs):
            start = np.array(edge["start"], dtype=np.float32)
            end = np.array(edge["end"], dtype=np.float32)
            led_count = edge["leds"]
            
            # Interpolate positions along this edge
            # Use linspace to evenly distribute LEDs
            positions = self._interpolate_edge(start, end, led_count)
            all_positions.extend(positions)
        
        return np.array(all_positions, dtype=np.float32)
    
    def _interpolate_edge(self, start: np.ndarray, end: np.ndarray, 
                          led_count: int) -> List[np.ndarray]:
        """
        Interpolate LED positions along a single edge.
        
        Args:
            start: Starting point [x, y, z]
            end: Ending point [x, y, z]
            led_count: Number of LEDs along this edge
        
        Returns:
            List of positions, including start but excluding end
            (to avoid duplicates when edges connect)
        """
        if led_count <= 0:
            return []
        
        if led_count == 1:
            # Single LED: place at start
            return [start]
        
        # Create led_count evenly spaced points from start to end
        # Include start, exclude end (end becomes start of next edge)
        positions = []
        for i in range(led_count):
            t = i / led_count  # Parameter from 0 to almost 1
            pos = start + t * (end - start)
            positions.append(pos)
        
        return positions
    
    def _validate(self):
        """Validate that LED counts match and positions are reasonable."""
        # Check total LED count
        declared_total = sum(edge["leds"] for edge in self.edge_defs)
        actual_total = len(self.led_positions)
        
        if declared_total != self.total_leds:
            raise ValueError(
                f"Edge LED counts sum to {declared_total}, "
                f"but total_leds is {self.total_leds}"
            )
        
        if actual_total != self.total_leds:
            raise ValueError(
                f"Generated {actual_total} positions, "
                f"expected {self.total_leds}"
            )
        
        # Check for NaN or infinite values
        if not np.all(np.isfinite(self.led_positions)):
            raise ValueError("Generated positions contain NaN or infinite values")
    
    def get_positions(self) -> np.ndarray:
        """
        Get LED positions as numpy array.
        
        Returns:
            np.ndarray of shape (total_leds, 3)
        """
        return self.led_positions
    
    def get_positions_list(self) -> List[Tuple[float, float, float]]:
        """
        Get LED positions as list of tuples (for JSON serialization).
        
        Returns:
            List of (x, y, z) tuples
        """
        return [tuple(float(x) for x in pos) for pos in self.led_positions]
    
    def get_bounds(self) -> Dict[str, Tuple[float, float]]:
        """
        Get bounding box of geometry.
        
        Returns:
            Dict with 'x', 'y', 'z' keys, each containing (min, max)
        """
        if len(self.led_positions) == 0:
            return {'x': (0, 0), 'y': (0, 0), 'z': (0, 0)}
        
        mins = self.led_positions.min(axis=0)
        maxs = self.led_positions.max(axis=0)
        
        return {
            'x': (float(mins[0]), float(maxs[0])),
            'y': (float(mins[1]), float(maxs[1])),
            'z': (float(mins[2]), float(maxs[2])),
        }
    
    def get_center(self) -> Tuple[float, float, float]:
        """
        Get geometric center of all LEDs.
        
        Returns:
            (x, y, z) center point
        """
        if len(self.led_positions) == 0:
            return (0.0, 0.0, 0.0)
        
        center = self.led_positions.mean(axis=0)
        return tuple(float(x) for x in center)
    
    def get_info(self) -> Dict:
        """
        Get geometry information for debugging.
        
        Returns:
            Dict with geometry metadata
        """
        bounds = self.get_bounds()
        center = self.get_center()
        
        return {
            "name": self.name,
            "total_leds": self.total_leds,
            "edge_count": len(self.edge_defs),
            "bounds": bounds,
            "center": center,
        }


def load_geometry_from_file(geometry_name: str) -> GeometryEngine:
    """
    Load geometry definition from geometries/ folder.
    
    Args:
        geometry_name: Name of geometry file (without .py extension)
    
    Returns:
        GeometryEngine instance
    """
    import importlib.util
    import os
    
    # Look for geometry file
    geom_path = os.path.join("geometries", f"{geometry_name}.py")
    
    if not os.path.exists(geom_path):
        raise FileNotFoundError(f"Geometry file not found: {geom_path}")
    
    # Load module dynamically
    spec = importlib.util.spec_from_file_location(f"geometry_{geometry_name}", geom_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    
    # Check if module provides custom engine
    if hasattr(module, "__custom_engine__"):
        return module.__custom_engine__
    
    # Otherwise use standard geometry definition
    if not hasattr(module, "geometry"):
        raise ValueError(f"Geometry file {geom_path} must define 'geometry' variable")
    
    return GeometryEngine(module.geometry)


if __name__ == "__main__":
    # Test with a simple pyramid
    test_geometry = {
        "name": "Test Pyramid",
        "total_leds": 120,
        "edges": [
            {"start": [0, 0, 0], "end": [1, 0, 0], "leds": 30},
            {"start": [1, 0, 0], "end": [0.5, 0, 0.866], "leds": 30},
            {"start": [0.5, 0, 0.866], "end": [0, 0, 0], "leds": 30},
            {"start": [0, 0, 0], "end": [0.5, 1, 0.433], "leds": 30},
        ]
    }
    
    engine = GeometryEngine(test_geometry)
    print(f"Loaded: {engine.name}")
    print(f"LED count: {engine.total_leds}")
    print(f"Bounds: {engine.get_bounds()}")
    print(f"Center: {engine.get_center()}")
    print(f"First 3 LEDs: {engine.get_positions()[:3]}")

