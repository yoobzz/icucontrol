"""
WLED Client for 3D Preview
Direct integration with WLED - bypasses LedFX completely.
"""

import requests
import json
import time
import logging
import threading
import websocket
from typing import List, Tuple, Optional, Callable

logger = logging.getLogger(__name__)


class WLEDClient:
    """
    Client for communicating directly with WLED.
    
    Supports:
    1. REST API polling - simple, works always
    2. WebSocket real-time - best performance
    3. UDP listening - for mirroring
    """
    
    def __init__(self, host: str = "192.168.1.100", port: int = 80):
        """
        Initialize WLED client.
        
        Args:
            host: WLED device IP address
            port: WLED HTTP port (default 80)
        """
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        
        self.connected = False
        self.led_count = 0
        self.device_name = "Unknown"
        self.latest_colors = None
        self.latest_colors_timestamp = None  # Track when colors were last updated
        self.ws_should_reconnect = False  # Flag for auto-reconnect
        self.ws_reconnect_attempts = 0
        self.max_reconnect_attempts = 10
        
        self.ws = None
        self.ws_thread = None
        self.last_set_leds_time = 0  # Throttling for set_leds
        self.min_set_leds_interval = 0.05  # Minimum 50ms between updates (20 FPS max)
        
    def connect(self) -> bool:
        """
        Connect to WLED and get device info.
        
        Returns:
            True if connection successful
        """
        try:
            # Get device info with retry logic for 503 errors
            max_retries = 5
            response = None
            for attempt in range(max_retries):
                try:
                    response = requests.get(f"{self.base_url}/json/info", timeout=3)
                    if response.status_code == 200:
                        break
                    elif response.status_code == 503 and attempt < max_retries - 1:
                        wait_time = 1.0 * (attempt + 1)  # Exponential backoff: 1s, 2s, 3s, 4s
                        logger.info(f"WLED busy (503), retrying in {wait_time:.1f}s... (attempt {attempt + 1}/{max_retries})")
                        time.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"WLED returned status {response.status_code}")
                        return False
                except Exception as e:
                    if attempt < max_retries - 1:
                        wait_time = 1.0 * (attempt + 1)
                        logger.debug(f"Connection error: {e}, retrying in {wait_time:.1f}s...")
                        time.sleep(wait_time)
                        continue
                    else:
                        logger.error(f"Failed to connect to WLED: {e}")
                        return False
            
            if not response or response.status_code != 200:
                logger.error(f"WLED connection failed after {max_retries} attempts")
                return False
            
            info = response.json()
            self.led_count = info.get("leds", {}).get("count", 0)
            self.device_name = info.get("name", "WLED")
            version = info.get("ver", "unknown")
            
            logger.info(f"Connected to WLED: {self.device_name}")
            logger.info(f"Version: {version}")
            logger.info(f"LED count: {self.led_count}")
            
            self.connected = True
            return True
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to connect to WLED at {self.base_url}: {e}")
            logger.error(f"Make sure WLED is running and accessible at {self.host}")
            return False
    
    def get_colors_rest(self) -> Optional[List[Tuple[int, int, int]]]:
        """
        Get current LED colors via REST API.
        
        Note: WLED's standard API doesn't return individual LED colors.
        This returns the current segment color or reads from live data if available.
        
        Returns:
            List of (r, g, b) tuples, or None if failed
        """
        try:
            # Try to get state
            response = requests.get(f"{self.base_url}/json/state", timeout=0.5)
            if response.status_code == 200:
                state = response.json()
                
                # Get first segment color as fallback
                seg = state.get("seg", [{}])[0]
                colors_array = seg.get("col", [[255, 255, 255]])[0]
                
                # Return same color for all LEDs (limitation of REST API)
                # For real-time individual LED colors, use WebSocket or UDP
                r, g, b = colors_array[0], colors_array[1], colors_array[2]
                return [(r, g, b)] * self.led_count
            
            return None
            
        except requests.exceptions.RequestException as e:
            logger.debug(f"REST API error: {e}")
            return None
    
    def get_colors(self) -> Optional[List[Tuple[int, int, int]]]:
        """
        Get current LED colors (returns cached from WebSocket if available and recent).
        
        Returns:
            List of (r, g, b) tuples, or None if failed
        """
        # Use cached colors only if they're fresh (less than 2 seconds old)
        if self.latest_colors and self.latest_colors_timestamp:
            age = time.time() - self.latest_colors_timestamp
            if age < 2.0:  # 2 second timeout
                return self.latest_colors
            else:
                logger.debug(f"WebSocket data too old ({age:.1f}s), using fallback")
        
        # Fallback to REST API
        return self.get_colors_rest()
    
    def start_websocket(self):
        """
        Start WebSocket connection for real-time LED data.
        
        WLED WebSocket provides live LED color data.
        """
        self.ws_should_reconnect = True  # Enable auto-reconnect
        def on_message(ws, message):
            """Handle WebSocket messages from WLED."""
            # WLED sends data in BINARY format (raw bytes)
            if isinstance(message, bytes):
                # Binary data - parse color format
                # IMPORTANT: WS2812B uses GRB format (not RGB!)
                # Format: [G,R,B,G,R,B,G,R,B...] for each LED
                colors = []
                
                logger.debug(f"Received binary message: {len(message)} bytes = ~{len(message)//3} LEDs")
                
                for i in range(0, len(message), 3):
                    if i + 2 < len(message):
                        # WLED format: Green, Blue, Red (GBR)
                        # Green OK, but Red and Blue are swapped
                        g, b, r = message[i], message[i+1], message[i+2]
                        colors.append((r, g, b))  # Convert to RGB
                
                if colors:
                    logger.debug(f"Parsed {len(colors)} LED colors (GRB→RGB). First 3: {colors[:3]}")
                    self.latest_colors = colors
                    self.latest_colors_timestamp = time.time()
                    
            else:
                # JSON message (state info, not LED data)
                try:
                    data = json.loads(message)
                    logger.debug(f"WebSocket JSON keys: {list(data.keys())}")
                    
                    # Check if it contains LED data in JSON format
                    if "leds" in data:
                        leds = data["leds"]
                        colors = []
                        for i in range(0, len(leds), 3):
                            if i + 2 < len(leds):
                                r, g, b = leds[i], leds[i+1], leds[i+2]
                                colors.append((r, g, b))
                        if colors:
                            self.latest_colors = colors
                            self.latest_colors_timestamp = time.time()
                except Exception as e:
                    logger.debug(f"WebSocket JSON parse error: {e}")
        
        def on_error(ws, error):
            """Handle WebSocket errors."""
            logger.error(f"WebSocket error: {error}")
        
        def on_close(ws, close_status_code, close_msg):
            """Handle WebSocket close."""
            logger.info(f"WebSocket connection closed (code: {close_status_code})")
            # Auto-reconnect if we should be connected
            if self.ws_should_reconnect and self.ws_reconnect_attempts < self.max_reconnect_attempts:
                self.ws_reconnect_attempts += 1
                logger.info(f"Attempting WebSocket reconnect ({self.ws_reconnect_attempts}/{self.max_reconnect_attempts})...")
                time.sleep(2)  # Wait before reconnect
                if self.connected:  # Only reconnect if we're still supposed to be connected
                    self.start_websocket()
        
        def on_open(ws):
            """Handle WebSocket open."""
            logger.info("WebSocket connected to WLED")
            self.ws_reconnect_attempts = 0  # Reset on successful connection
            # Request live LED data
            try:
                ws.send('{"lv":true}')  # Enable live view
            except Exception as e:
                logger.error(f"Failed to send live view request: {e}")
        
        # Create WebSocket connection
        ws_url = f"ws://{self.host}:{self.port}/ws"
        self.ws = websocket.WebSocketApp(
            ws_url,
            on_message=on_message,
            on_error=on_error,
            on_close=on_close,
            on_open=on_open
        )
        
        # Run in separate thread
        self.ws_thread = threading.Thread(target=self.ws.run_forever, daemon=True)
        self.ws_thread.start()
        
        logger.info(f"WebSocket client started for {ws_url}")
    
    def start_polling(self, callback: Callable[[List[Tuple[int, int, int]]], None],
                     fps: int = 30):
        """
        Start polling WLED for color updates via REST API.
        
        Use this if WebSocket doesn't work.
        
        Args:
            callback: Function to call with color data
            fps: Target frame rate
        """
        def poll_loop():
            interval = 1.0 / fps
            while self.connected:
                colors = self.get_colors_rest()
                if colors:
                    callback(colors)
                time.sleep(interval)
        
        thread = threading.Thread(target=poll_loop, daemon=True)
        thread.start()
        logger.info(f"Started REST API polling at {fps} FPS")
    
    def set_color(self, r: int, g: int, b: int):
        """
        Set solid color on all LEDs.
        
        Args:
            r, g, b: RGB values (0-255)
        """
        try:
            data = {
                "on": True,
                "seg": [{
                    "col": [[r, g, b]]
                }]
            }
            requests.post(f"{self.base_url}/json/state", json=data, timeout=1)
        except Exception as e:
            logger.error(f"Failed to set color: {e}")
    
    def set_effect(self, effect_id: int, speed: int = 128, intensity: int = 128):
        """
        Set WLED effect for all segments.
        
        Args:
            effect_id: WLED effect ID (0-100+)
            speed: Effect speed (0-255)
            intensity: Effect intensity (0-255)
        """
        try:
            # Set effect for all 3 segments (0, 1, 2) with start/stop to match segment configuration
            data = {
                "on": True,
                "bri": 255,  # Ensure brightness is max
                "seg": [
                    {
                        "id": 0,
                        "start": 0,
                        "stop": 32,
                        "on": True,
                        "frz": False,  # Unfreeze segment
                        "fx": effect_id,
                        "sx": speed,
                        "ix": intensity
                    },
                    {
                        "id": 1,
                        "start": 32,
                        "stop": 65,
                        "on": True,
                        "frz": False,  # Unfreeze segment
                        "fx": effect_id,
                        "sx": speed,
                        "ix": intensity
                    },
                    {
                        "id": 2,
                        "start": 65,
                        "stop": 98,
                        "on": True,
                        "frz": False,  # Unfreeze segment
                        "fx": effect_id,
                        "sx": speed,
                        "ix": intensity
                    }
                ]
            }
            requests.post(f"{self.base_url}/json/state", json=data, timeout=1)
            logger.info(f"Set effect {effect_id} for all segments (0, 1, 2) with speed={speed}, intensity={intensity}")
        except Exception as e:
            logger.error(f"Failed to set effect: {e}")
    
    def set_brightness(self, brightness: int):
        """
        Set global brightness.
        
        Args:
            brightness: 0-255
        """
        try:
            data = {"bri": brightness}
            requests.post(f"{self.base_url}/json/state", json=data, timeout=1)
        except Exception as e:
            logger.error(f"Failed to set brightness: {e}")
    
    def set_leds(self, colors: List[Tuple[int, int, int]]):
        """
        Set individual LED colors without changing segment configuration.
        Only sends LED colors (i) without setting fx, start, stop - allows changing segments in WLED UI.
        
        Args:
            colors: List of (r, g, b) tuples for each LED
        """
        # Throttling: don't send updates too frequently
        current_time = time.time()
        time_since_last = current_time - self.last_set_leds_time
        if time_since_last < self.min_set_leds_interval:
            return  # Skip this update, too soon
        
        try:
            # Convert to WLED format: [[r,g,b], [r,g,b], ...]
            led_data = [[r, g, b] for r, g, b in colors]
            
            # Send segment configuration with fx:0, start, stop to set up segments
            # Segment 0: 32 LEDs (0-31), Segment 1: 33 LEDs (32-64, REVERSED), Segment 2: 33 LEDs (65-97)
            # Segment 1: hand_detector.py reverses the target position, so we need to reverse colors here
            # to match the reversed direction in WLED (apex → v1 → mid_v1_v2 is reversed)
            segment1_colors = led_data[32:65]
            segment1_colors_reversed = list(reversed(segment1_colors))
            
            data = {
                "on": True,
                "seg": [
                    {
                        "id": 0,
                        "start": 0,
                        "stop": 32,
                        "fx": 0,  # Effect 0 = Solid (uses individual colors)
                        "i": led_data[0:32]  # LEDs 0-31
                    },
                    {
                        "id": 1,
                        "start": 32,
                        "stop": 65,
                        "fx": 0,
                        "i": segment1_colors_reversed  # LEDs 32-64, REVERSED to match WLED direction
                    },
                    {
                        "id": 2,
                        "start": 65,
                        "stop": 98,
                        "fx": 0,
                        "i": led_data[65:98]  # LEDs 65-97
                    }
                ]
            }
            
            # Use reasonable timeout for real-time updates
            response = requests.post(
                f"{self.base_url}/json/state",
                json=data,
                timeout=0.5  # 500ms timeout - give WLED time to process
            )
            
            if response.status_code == 200:
                self.last_set_leds_time = current_time  # Update timestamp only on success
            elif response.status_code == 503:
                logger.debug(f"WLED busy (503) - may be overloaded, skipping this update")
            else:
                logger.warning(f"WLED returned status {response.status_code}")
        except Exception as e:
            logger.debug(f"Failed to set LEDs (non-critical): {e}")
    
    def get_effects_list(self) -> List[str]:
        """
        Get list of available WLED effects.
        
        Returns:
            List of effect names
        """
        try:
            response = requests.get(f"{self.base_url}/json/pal", timeout=2)
            if response.status_code == 200:
                # WLED returns effects info
                return response.json()
        except Exception as e:
            logger.error(f"Failed to get effects: {e}")
        
        return []
    
    def disconnect(self):
        """Disconnect from WLED."""
        logger.info("Disconnecting from WLED...")
        self.connected = False
        self.ws_should_reconnect = False  # Disable auto-reconnect
        
        if self.ws:
            try:
                self.ws.close()
                logger.info("WebSocket closed")
            except Exception as e:
                logger.debug(f"Error closing WebSocket: {e}")
            finally:
                self.ws = None
        
        # Wait for thread to finish (with timeout)
        if self.ws_thread and self.ws_thread.is_alive():
            logger.debug("Waiting for WebSocket thread to finish...")
            self.ws_thread.join(timeout=2.0)
            if self.ws_thread.is_alive():
                logger.warning("WebSocket thread did not finish in time")
        
        self.latest_colors = None
        self.latest_colors_timestamp = None
        logger.info("Disconnected from WLED")


class WLEDDemoGenerator:
    """
    Demo color generator that mimics WLED effects.
    Useful when WLED is not available.
    """
    
    def __init__(self, led_count: int):
        self.led_count = led_count
        self.time = 0.0
    
    def get_colors_rainbow(self) -> List[Tuple[int, int, int]]:
        """Rainbow wave effect."""
        import colorsys
        colors = []
        for i in range(self.led_count):
            hue = (i / self.led_count + self.time) % 1.0
            r, g, b = colorsys.hsv_to_rgb(hue, 1.0, 1.0)
            colors.append((int(r * 255), int(g * 255), int(b * 255)))
        self.time += 0.01
        return colors
    
    def get_colors_fire(self) -> List[Tuple[int, int, int]]:
        """Fire effect."""
        import random
        colors = []
        for i in range(self.led_count):
            # Fire colors: red-orange-yellow
            r = random.randint(180, 255)
            g = random.randint(0, int(r * 0.5))
            b = 0
            colors.append((r, g, b))
        return colors


if __name__ == "__main__":
    # Test WLED connection
    logging.basicConfig(level=logging.INFO)
    
    # Change this to your WLED IP
    WLED_IP = "192.168.1.100"
    
    print(f"\n{'='*60}")
    print(f"Testing WLED connection to {WLED_IP}")
    print(f"{'='*60}\n")
    
    client = WLEDClient(host=WLED_IP)
    
    if client.connect():
        print(f"✓ Connected!")
        print(f"  Device: {client.device_name}")
        print(f"  LEDs: {client.led_count}")
        
        # Test getting colors
        colors = client.get_colors_rest()
        if colors:
            print(f"  Colors: {colors[:3]}... (showing first 3)")
        
        # Test WebSocket
        print("\nTesting WebSocket...")
        client.start_websocket()
        time.sleep(2)
        
        if client.latest_colors:
            print(f"✓ WebSocket working! Got {len(client.latest_colors)} LED colors")
        else:
            print("⚠ WebSocket not returning LED data (this is normal for some WLED configs)")
        
        client.disconnect()
    else:
        print(f"✗ Could not connect to WLED at {WLED_IP}")
        print(f"  Make sure:")
        print(f"  1. WLED is running")
        print(f"  2. IP address is correct")
        print(f"  3. Device is on same network")
        print(f"\nUsing demo mode instead...")
        
        demo = WLEDDemoGenerator(120)
        colors = demo.get_colors_rainbow()
        print(f"✓ Demo mode: generated {len(colors)} colors")

