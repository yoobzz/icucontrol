#!/usr/bin/env python3
"""
WLED 3D Preview Server
Direct integration with WLED - no LedFX needed!
"""

import argparse
import logging
import time
import signal
import sys
import threading
from queue import Queue
from flask import Flask, render_template, jsonify, send_from_directory
from flask_socketio import SocketIO, emit
from flask_cors import CORS
import os
from typing import Optional, List, Tuple

from geometry_engine import load_geometry_from_file, GeometryEngine
from wled_client import WLEDClient, WLEDDemoGenerator
from hand_detector import HandDetector
import cv2
import base64

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Flask app
app = Flask(__name__, static_folder='static', static_url_path='')
app.config['SECRET_KEY'] = 'wled-3d-preview-secret'
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*", async_mode='threading')

# Global state
geometry_engine: GeometryEngine = None
wled_client: WLEDClient = None
demo_generator: WLEDDemoGenerator = None
hand_detector: HandDetector = None
hand_colors_cache: Optional[List[Tuple[int, int, int]]] = None
color_mode = 0  # Color mode (0=rainbow, 1=red, 2=green, 3=blue, 4=white, 5=cyan)
control_mode = 'freemode'  # Control mode: 'freemode' (hand control), 'wled_effects' (WLED effect control)
wled_queue: Queue = Queue(maxsize=1)  # Queue for WLED updates (size 1 = drop old, keep latest)

# WLED Effects list
WLED_EFFECTS = [
    {"id": 0, "name": "Solid", "desc": "Jednolity kolor"},
    {"id": 1, "name": "Blink", "desc": "Miganie"},
    {"id": 2, "name": "Breathe", "desc": "Pulsowanie"},
    {"id": 9, "name": "Rainbow", "desc": "Tęcza"},
    {"id": 10, "name": "Rainbow Cycle", "desc": "Tęczowy cykl"},
    {"id": 11, "name": "Scan", "desc": "Skanowanie"},
    {"id": 12, "name": "Theater Chase", "desc": "Teatralny pościg"},
    {"id": 26, "name": "Fireworks", "desc": "Fajerwerki"},
    {"id": 27, "name": "Rain", "desc": "Deszcz"},
    {"id": 35, "name": "Plasma", "desc": "Plazma"},
    {"id": 45, "name": "Fire 2012", "desc": "Ogień"},
    {"id": 55, "name": "Colortwinkle", "desc": "Kolorowe miganie"},
]
current_wled_effect_index = 0  # Current index in WLED_EFFECTS list
last_finger_count = None  # Last finger count for debouncing effect changes

config = {
    'fps': 60,
    'demo_mode': False,
    'wled_connected': False,
    'hand_detection_enabled': False,
    'hand_control_active': False,  # When True, hand colors override WLED
    'control_mode': 'freemode',  # Current control mode
}


@app.route('/')
def index():
    """Serve main page."""
    return send_from_directory('static', 'pro.html')


@app.route('/camera')
def camera_preview():
    """Serve camera preview page."""
    return send_from_directory('static', 'camera.html')


@app.route('/api/camera_frame')
def get_camera_frame():
    """Get current camera frame as JPEG."""
    global hand_detector
    
    if not hand_detector:
        return jsonify({'error': 'Hand detector not initialized'}), 404
    
    if not config.get('hand_detection_enabled', False):
        return jsonify({'error': 'Hand detection not enabled'}), 404
    
    try:
        frame = hand_detector.get_frame()
        if frame is None:
            # Return a black frame placeholder
            black_frame = np.zeros((480, 640, 3), dtype=np.uint8)
            cv2.putText(black_frame, 'Waiting for camera...', (150, 240), 
                       cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
            frame = black_frame
        
        # Encode frame as JPEG
        ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if not ret:
            return jsonify({'error': 'Failed to encode frame'}), 500
        
        # Convert to base64
        frame_base64 = base64.b64encode(buffer).decode('utf-8')
        
        return jsonify({
            'frame': f'data:image/jpeg;base64,{frame_base64}',
            'hand_detected': hand_detector.is_detected() if hand_detector else False
        })
    except Exception as e:
        logger.error(f"Error getting camera frame: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/geometry')
def get_geometry():
    """
    Get geometry definition (LED positions).
    
    Returns:
        JSON with positions and metadata
    """
    if not geometry_engine:
        return jsonify({'error': 'No geometry loaded'}), 500
    
    return jsonify({
        'name': geometry_engine.name,
        'total_leds': geometry_engine.total_leds,
        'positions': geometry_engine.get_positions_list(),
        'bounds': geometry_engine.get_bounds(),
        'center': geometry_engine.get_center(),
        'info': geometry_engine.get_info(),
    })


@app.route('/api/status')
def get_status():
    """Get server status."""
    return jsonify({
        'geometry_loaded': geometry_engine is not None,
        'wled_connected': config['wled_connected'],
        'demo_mode': config['demo_mode'],
        'fps': config['fps'],
        'led_count': geometry_engine.total_leds if geometry_engine else 0,
    })


def frame_loop():
    """
    Main loop that generates and broadcasts LED frames.
    Runs in background thread via SocketIO.
    """
    logger.info("Starting frame loop...")
    frame_interval = 1.0 / config['fps']
    
    global hand_colors_cache
    
    while True:
        start_time = time.time()
        
        # Priority 1: Hand control colors (if active)
        colors = None
        if config.get('hand_control_active') and hand_colors_cache:
            colors = hand_colors_cache
        # If hand detection is enabled but no hand detected, turn off all LEDs (black background)
        elif config.get('hand_detection_enabled'):
            colors = [(0, 0, 0)] * geometry_engine.total_leds if geometry_engine else None
        # Priority 2: WLED colors (unless hand is controlling)
        elif not config['demo_mode']:
            if wled_client and config['wled_connected']:
                colors = wled_client.get_colors()
                if colors is None:
                    # WLED didn't return colors, fall back to demo
                    logger.debug("WLED returned None, using demo fallback")
                    colors = demo_generator.get_colors_rainbow() if demo_generator else None
            else:
                colors = demo_generator.get_colors_rainbow() if demo_generator else None
        # Priority 3: Demo mode
        else:
            colors = demo_generator.get_colors_rainbow() if demo_generator else None
        
        # Always ensure we have colors (safety fallback)
        if not colors and demo_generator:
            logger.warning("No colors available, using demo fallback")
            colors = demo_generator.get_colors_rainbow()
        
        # NOTE: Segment reversal is handled in WLED directly
        # User has "Reverse direction" enabled for Segment 1 in WLED
        # So we don't need to reverse here
        
        # Take only first N colors to match geometry LED count
        if colors and geometry_engine and len(colors) > geometry_engine.total_leds:
            colors = colors[:geometry_engine.total_leds]
        
        # Always broadcast - frame loop should never stop
        if colors:
            # Convert to hex strings for efficient transmission
            hex_colors = ['#{:02x}{:02x}{:02x}'.format(r, g, b) for r, g, b in colors]
            socketio.emit('frame', {'colors': hex_colors}, namespace='/')
        else:
            # This should never happen, but log if it does
            logger.error("Frame loop: No colors to send!")
        
        # Sleep to maintain target FPS
        elapsed = time.time() - start_time
        sleep_time = max(0, frame_interval - elapsed)
        time.sleep(sleep_time)


@socketio.on('connect')
def handle_connect():
    """Handle client connection."""
    logger.info(f"Client connected")
    
    # Send initial geometry
    if geometry_engine:
        emit('geometry', {
            'name': geometry_engine.name,
            'total_leds': geometry_engine.total_leds,
            'positions': geometry_engine.get_positions_list(),
            'bounds': geometry_engine.get_bounds(),
            'center': geometry_engine.get_center(),
        })


@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection."""
    logger.info("Client disconnected")

@socketio.on('set_color_mode')
def handle_set_color_mode(data):
    """Handle color mode change from frontend."""
    global color_mode
    mode = data.get('mode', 0)
    color_mode = mode
    logger.info(f"Color mode set to {mode}")


@socketio.on('set_control_mode')
def handle_set_control_mode(data):
    """Handle control mode change from frontend."""
    global control_mode, wled_queue
    mode = data.get('mode', 'freemode')
    control_mode = mode
    config['control_mode'] = mode
    
    # Clear WLED queue when switching modes to prevent old colors interfering
    if mode == 'wled_effects':
        try:
            while not wled_queue.empty():
                wled_queue.get_nowait()
            logger.info("WLED queue cleared for wled_effects mode")
        except:
            pass
    
    logger.info(f"Control mode set to {mode}")


def wled_worker_thread():
    """Worker thread that processes WLED requests from queue."""
    global wled_client, wled_queue
    while True:
        try:
            colors = wled_queue.get(timeout=1.0)  # Wait up to 1 second
            # Only process colors in freemode or icu mode - in wled_effects mode, effects are controlled separately
            if wled_client and colors and config.get('control_mode') in ['freemode', 'icu']:
                try:
                    wled_client.set_leds(colors)
                except Exception:
                    pass  # Ignore errors
            wled_queue.task_done()
        except:
            pass  # Timeout is normal, just continue


def hand_detection_loop():
    """
    Loop that sends hand position updates and controls LEDs.
    Runs in background thread.
    """
    logger.info("Starting hand detection loop...")
    update_interval = 1.0 / 15  # 15 FPS for position updates (further reduced to reduce flickering)
    
    global hand_colors_cache, wled_queue
    
    while True:
        start_time = time.time()
        
        if config['hand_detection_enabled'] and hand_detector:
            hand_pos = hand_detector.get_hand_position()
            
            # For ICU mode, always process (even without hand detection)
            if config['control_mode'] == 'icu':
                # In ICU mode, create hand_pos dict even if no hand detected
                if not hand_pos or not hand_pos.get('detected'):
                    hand_pos = {'detected': False}
                
                # Update ICU animation state only if active (triggered by wave gesture)
                with hand_detector.lock:
                    if hand_detector.icu_active:
                        hand_detector._update_icu_animation()
                    
                    # Get ICU state and add to hand_pos
                    hand_pos['icu_active'] = hand_detector.icu_active
                    hand_pos['icu_wave_progress'] = hand_detector.icu_wave_progress.copy()
                    hand_pos['icu_splash_progress'] = hand_detector.icu_splash_progress
                    hand_pos['icu_gradient_phase'] = hand_detector.icu_gradient_phase
            
            if hand_pos and hand_pos.get('detected'):
                # Broadcast hand position to all clients
                socketio.emit('hand_position', hand_pos, namespace='/')
                
                # Process hand control in freemode or icu mode
                if config['control_mode'] in ['freemode', 'icu']:
                    # Map hand position to LED colors (include color_mode and control_mode from global)
                    if geometry_engine:
                        # Add color_mode and control_mode to hand_pos dict
                        hand_pos_with_mode = hand_pos.copy()
                        hand_pos_with_mode['color_mode'] = color_mode
                        hand_pos_with_mode['control_mode'] = config['control_mode']
                        led_colors = hand_detector.map_to_led_colors(
                            geometry_engine.total_leds,
                            hand_pos_with_mode
                        )
                        
                        # Cache colors for frame_loop to use
                        hand_colors_cache = led_colors
                        config['hand_control_active'] = True
                        
                        # Send colors to WLED via queue (non-blocking, queue keeps only latest)
                        if wled_client:
                            try:
                                wled_queue.put_nowait(led_colors)  # Put in queue, drop old if full
                            except:
                                pass  # Queue full is OK, just skip
                        
                        # frame_loop will send colors to visualization via 'frame' event (always at 30 FPS)
            elif config['control_mode'] == 'icu':
                # ICU mode: process animation even without hand detection
                if geometry_engine:
                    # Create hand_pos dict with ICU state (even if no hand)
                    hand_pos_icu = hand_pos if hand_pos else {'detected': False}
                    hand_pos_icu['color_mode'] = color_mode
                    hand_pos_icu['control_mode'] = 'icu'
                    
                    # Get ICU state from detector
                    with hand_detector.lock:
                        hand_pos_icu['icu_active'] = hand_detector.icu_active
                        hand_pos_icu['icu_wave_progress'] = hand_detector.icu_wave_progress.copy()
                        hand_pos_icu['icu_splash_progress'] = hand_detector.icu_splash_progress
                        hand_pos_icu['icu_gradient_phase'] = hand_detector.icu_gradient_phase
                    
                    led_colors = hand_detector.map_to_led_colors(
                        geometry_engine.total_leds,
                        hand_pos_icu
                    )
                    
                    # Cache colors for frame_loop to use
                    hand_colors_cache = led_colors
                    config['hand_control_active'] = True
                    
                    # Send colors to WLED via queue
                    if wled_client:
                        try:
                            wled_queue.put_nowait(led_colors)
                        except:
                            pass
        elif config['control_mode'] == 'wled_effects':
            # WLED Effects mode (only when hand detected)
            if hand_pos and hand_pos.get('detected'):
                    # WLED Effects mode: change effects by gestures
                    global current_wled_effect_index, last_finger_count
                    if geometry_engine and wled_client:
                        # Get first hand for effect control
                        hands_list = hand_pos.get('hands', [])
                        first_hand = hands_list[0] if hands_list else {}
                        if first_hand:
                            # Control effects by finger count (1-5 fingers = effects 0-4, or cycle through effects)
                            finger_count = first_hand.get('fingers', 5)
                            
                            # Debouncing: only change effect when finger count changes
                            if finger_count != last_finger_count:
                                last_finger_count = finger_count
                                
                                # Map finger count to effect index (1 finger = effect 0, 2 fingers = effect 1, etc., 5 fingers = cycle)
                                if finger_count <= 4 and finger_count >= 1:
                                    new_effect_index = finger_count - 1  # 1->0, 2->1, 3->2, 4->3
                                elif finger_count >= 5:
                                    # 5 fingers or more - use next effect in cycle
                                    new_effect_index = (current_wled_effect_index + 1) % len(WLED_EFFECTS)
                                else:
                                    # 0 fingers or invalid - keep current
                                    new_effect_index = current_wled_effect_index
                                
                                # Only change effect if it's different
                                if new_effect_index != current_wled_effect_index:
                                    current_wled_effect_index = new_effect_index
                                    effect = WLED_EFFECTS[current_wled_effect_index]
                                    try:
                                        wled_client.set_effect(effect['id'], speed=128, intensity=128)
                                        logger.info(f"WLED effect changed to: {effect['name']} (ID: {effect['id']}) - finger count: {finger_count}")
                                        # Broadcast effect change to clients
                                        socketio.emit('wled_effect_changed', {
                                            'effect_id': effect['id'],
                                            'effect_name': effect['name'],
                                            'effect_desc': effect['desc']
                                        }, namespace='/')
                                    except Exception as e:
                                        logger.error(f"Failed to set WLED effect: {e}")
                            
                            # Don't send hand colors in this mode - WLED handles effects
                            config['hand_control_active'] = False
                            hand_colors_cache = None
            else:
                # No hand detected
                if config['control_mode'] == 'freemode':
                    # Turn off all LEDs (black background) only in freemode
                    config['hand_control_active'] = False
                    hand_colors_cache = [(0, 0, 0)] * geometry_engine.total_leds if geometry_engine else None
                    
                    # Send black colors to WLED via queue (non-blocking)
                    if wled_client and geometry_engine:
                        try:
                            wled_queue.put_nowait(hand_colors_cache)  # Put in queue
                        except:
                            pass  # Queue full is OK
        
        # Sleep to maintain target update rate
        elapsed = time.time() - start_time
        sleep_time = max(0, update_interval - elapsed)
        time.sleep(sleep_time)


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description='WLED 3D Preview Server')
    
    parser.add_argument(
        '--geometry',
        default='pyramid',
        help='Geometry definition file (in geometries/ folder, without .py)'
    )
    
    parser.add_argument(
        '--wled-host',
        default='192.168.1.100',
        help='WLED device IP address (default: 192.168.1.100)'
    )
    
    parser.add_argument(
        '--wled-port',
        type=int,
        default=80,
        help='WLED HTTP port (default: 80)'
    )
    
    parser.add_argument(
        '--port',
        type=int,
        default=5000,
        help='Web server port (default: 5000)'
    )
    
    parser.add_argument(
        '--fps',
        type=int,
        default=30,
        help='Target frame rate (default: 30)'
    )
    
    parser.add_argument(
        '--demo',
        action='store_true',
        help='Run in demo mode (no WLED connection required)'
    )
    
    parser.add_argument(
        '--websocket',
        action='store_true',
        help='Use WLED WebSocket for real-time data (recommended)'
    )
    
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )
    
    parser.add_argument(
        '--hand-detection',
        action='store_true',
        help='Enable hand detection via camera for LED control'
    )
    
    parser.add_argument(
        '--camera-index',
        type=int,
        default=0,
        help='Camera device index (default: 0)'
    )
    
    return parser.parse_args()


def cleanup():
    """Cleanup on shutdown."""
    global wled_client, hand_detector
    logger.info("Cleaning up...")
    if wled_client:
        wled_client.disconnect()
    if hand_detector:
        hand_detector.stop()


def main():
    """Main entry point."""
    global geometry_engine, wled_client, demo_generator, person_detector, config, wled_queue
    
    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGINT, lambda s, f: (cleanup(), sys.exit(0)))
    signal.signal(signal.SIGTERM, lambda s, f: (cleanup(), sys.exit(0)))
    
    args = parse_args()
    
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    
    config['fps'] = args.fps
    config['demo_mode'] = args.demo
    
    # Load geometry
    logger.info(f"Loading geometry: {args.geometry}")
    try:
        geometry_engine = load_geometry_from_file(args.geometry)
        logger.info(f"Loaded {geometry_engine.name} with {geometry_engine.total_leds} LEDs")
        logger.info(f"Bounds: {geometry_engine.get_bounds()}")
    except Exception as e:
        logger.error(f"Failed to load geometry: {e}")
        return 1
    
    # Initialize demo generator (always available as fallback)
    demo_generator = WLEDDemoGenerator(geometry_engine.total_leds)
    
    # Connect to WLED (unless in demo mode)
    if not args.demo:
        logger.info(f"Connecting to WLED at {args.wled_host}:{args.wled_port}")
        wled_client = WLEDClient(host=args.wled_host, port=args.wled_port)
        
        if wled_client.connect():
            logger.info(f"✓ Connected to WLED: {wled_client.device_name}")
            config['wled_connected'] = True
            
            # Verify LED count matches
            if wled_client.led_count != geometry_engine.total_leds:
                logger.warning(
                    f"LED count mismatch: geometry has {geometry_engine.total_leds}, "
                    f"WLED device has {wled_client.led_count}"
                )
                logger.warning("Preview will show all LEDs from geometry, but colors may not match")
            
            # Start WebSocket if requested
            if args.websocket:
                logger.info("Starting WLED WebSocket connection...")
                wled_client.start_websocket()
                time.sleep(1)  # Give WebSocket time to connect
                
                if wled_client.latest_colors:
                    logger.info("✓ WebSocket receiving LED data!")
                else:
                    logger.warning("WebSocket connected but not receiving LED data")
                    logger.warning("This is normal if WLED doesn't send individual LED colors")
                    logger.warning("Using REST API fallback")
        else:
            logger.warning(f"Could not connect to WLED at {args.wled_host}")
            logger.warning("Using demo mode instead")
            config['demo_mode'] = True
            config['wled_connected'] = False
    else:
        logger.info("Running in demo mode (rainbow effect)")
    
    # Initialize hand detector if enabled
    if args.hand_detection:
        logger.info(f"Initializing hand detector (camera {args.camera_index})...")
        global hand_detector
        hand_detector = HandDetector(camera_index=args.camera_index)
        if hand_detector.start():
            config['hand_detection_enabled'] = True
            logger.info("✓ Hand detection enabled")
            # Start hand detection update loop
            socketio.start_background_task(hand_detection_loop)
        else:
            logger.warning("Failed to start hand detector, continuing without it")
            hand_detector = None
    
    # Start WLED worker thread (processes queue)
    global wled_queue
    if wled_client:
        wled_worker = threading.Thread(target=wled_worker_thread, daemon=True)
        wled_worker.start()
        logger.info("Started WLED worker thread")
    
    # Start frame loop in background
    socketio.start_background_task(frame_loop)
    
    # Start server
    logger.info("")
    logger.info("="*60)
    logger.info(f"🚀 WLED 3D Preview Server starting...")
    logger.info("="*60)
    logger.info(f"Server: http://localhost:{args.port}")
    logger.info(f"Geometry: {geometry_engine.name} ({geometry_engine.total_leds} LEDs)")
    logger.info(f"WLED: {'Connected' if config['wled_connected'] else 'Demo Mode'}")
    logger.info(f"FPS: {config['fps']}")
    logger.info("")
    logger.info("Open your browser to: http://localhost:{args.port}/simple.html")
    logger.info("="*60)
    logger.info("")
    logger.info("Press Ctrl+C to stop")
    
    try:
        socketio.run(app, host='0.0.0.0', port=args.port, debug=args.debug, allow_unsafe_werkzeug=True)
    except KeyboardInterrupt:
        logger.info("\nShutting down...")
        cleanup()
    
    return 0


if __name__ == '__main__':
    exit(main())

