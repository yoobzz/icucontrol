#!/usr/bin/env python3
"""
Hand Detection Module
Uses MediaPipe Hands to detect hand position and control LED colors.
"""

import cv2
import numpy as np
import logging
import threading
import time
import random
from typing import Optional, Dict, Tuple, List

logger = logging.getLogger(__name__)

# Try to import MediaPipe Hands
MEDIAPIPE_AVAILABLE = False
MEDIAPIPE_USE_TASKS = False
mp = None
try:
    import mediapipe as mp
    # Try to access solutions module (old API - preferred)
    try:
        _ = mp.solutions.hands
        MEDIAPIPE_AVAILABLE = True
        MEDIAPIPE_USE_TASKS = False
        logger.info("MediaPipe Hands available (solutions API - best!)")
    except AttributeError:
        # Try new Tasks API
        try:
            from mediapipe.tasks.python import vision
            from mediapipe import tasks
            MEDIAPIPE_AVAILABLE = True
            MEDIAPIPE_USE_TASKS = True
            logger.info("MediaPipe Hands available (Tasks API - requires model file)")
        except Exception:
            logger.warning("MediaPipe solutions API not available - will try Tasks API with model")
except ImportError:
    logger.warning("MediaPipe not installed - using OpenCV fallback")


class HandDetector:
    """
    Detects hand using MediaPipe Hands and maps position to LED control.
    """
    
    def __init__(self, camera_index: int = 0):
        """
        Initialize hand detector.
        
        Args:
            camera_index: Camera device index (default: 0 for laptop camera)
        """
        self.camera_index = camera_index
        self.cap = None
        self.running = False
        self.detection_thread = None
        
        # Hand detection - support multiple hands
        self.hand_detected = False
        self.hand_position = None  # (x, y, z) normalized 0-1 (legacy - first hand)
        self.hand_landmarks = None  # Legacy - first hand
        self.hands_landmarks = []  # List of all detected hands
        self.last_detection_time = None
        
        # Smoothing for hand position (reduces flickering) - increased for better stability
        self.position_history = []  # List of (x, y, z) tuples
        self.smoothing_window = 8  # Number of frames to average (increased for more stability)
        self.last_smoothed_x = None  # Last smoothed X position for additional stability
        self.detection_stability_count = 0  # Count consecutive detections for stability
        
        # Smoothing for finger gestures
        self.pinch_history = []  # History of pinch distances for smooth transitions
        self.last_pinch_distance = 1.0  # Last pinch distance for velocity detection
        self.pinch_velocity = 0.0  # Rate of change of pinch (for color transition effect)
        self.color_transition_timer = 0.0  # Timer for color transition (0-1, fades out)
        self.color_transition_progress = 0.0  # Progress of color transition (0-1)
        self.current_color_hue = 0.0  # Current color hue (0-1)
        self.target_color_hue = 0.0  # Target color hue for transition (0-1)
        self.smoothed_pinch_display = 1.0  # Smoothed pinch value for display (not for velocity)
        
        # New gesture detection
        self.last_hand_position = None  # For velocity calculation
        self.hand_velocity = 0.0  # Hand movement speed
        self.fist_timer = 0.0  # Timer for fist gesture (blinking effect)
        self.blink_phase = 0.0  # Phase for blinking animation
        
        # ICU mode animation state
        self.icu_active = False  # Whether ICU animation is currently active
        self.icu_wave_progress = [0.0, 0.0, 0.0]  # Progress (0-1) for waves from each base vertex (v0, v1, v2)
        self.icu_splash_progress = 0.0  # Progress (0-1) for splash effect at apex
        self.icu_gradient_phase = 0.0  # Phase (0-1) for flowing gradient after splash
        self.icu_wave_speed = 0.02  # Speed of wave progression per frame
        self.icu_splash_speed = 0.03  # Speed of splash expansion
        self.icu_gradient_speed = 0.01  # Speed of gradient flow
        self.last_icu_velocity = 0.0  # Last hand velocity for wave detection
        
        # MediaPipe setup
        self.mp_hands = None
        self.hands = None
        self.hand_landmarker = None  # For Tasks API
        self.mp_drawing = None
        self.mp_drawing_styles = None
        
        self.use_mediapipe = False
        use_tasks_api = MEDIAPIPE_USE_TASKS  # Local copy
        
        if MEDIAPIPE_AVAILABLE and mp is not None:
            if not use_tasks_api:
                # Old API (solutions) - BEST OPTION!
                try:
                    self.mp_hands = mp.solutions.hands
                    self.hands = self.mp_hands.Hands(
                        static_image_mode=False,
                        max_num_hands=2,  # Support two hands
                        min_detection_confidence=0.7,  # Higher for better stability
                        min_tracking_confidence=0.7    # Higher for better stability
                    )
                    self.mp_drawing = mp.solutions.drawing_utils
                    self.mp_drawing_styles = mp.solutions.drawing_styles
                    self.use_mediapipe = True
                    logger.info("✓ MediaPipe Hands initialized (solutions API - skeleton detection)")
                except Exception as e:
                    logger.warning(f"Failed to initialize MediaPipe Hands (solutions): {e}, trying Tasks API...")
                    # Fall through to Tasks API
                    use_tasks_api = True
            
            if use_tasks_api and not self.use_mediapipe:
                # New Tasks API - requires model file
                try:
                    from mediapipe.tasks.python import vision
                    from mediapipe import tasks
                    import os
                    
                    # Try to find model file (relative to this file)
                    script_dir = os.path.dirname(os.path.abspath(__file__))
                    model_path = os.path.join(script_dir, 'models', 'hand_landmarker.task')
                    if not os.path.exists(model_path):
                        # Try current directory
                        model_path = os.path.join('models', 'hand_landmarker.task')
                    
                    if os.path.exists(model_path):
                        base_options = tasks.BaseOptions(model_asset_path=model_path)
                        options = vision.HandLandmarkerOptions(
                            base_options=base_options,
                            num_hands=2,  # Support two hands
                            min_hand_detection_confidence=0.7,
                            min_hand_presence_confidence=0.7,
                            min_tracking_confidence=0.7,
                            running_mode=vision.RunningMode.VIDEO
                        )
                        self.hand_landmarker = vision.HandLandmarker.create_from_options(options)
                        self.use_mediapipe = True
                        logger.info(f"✓ MediaPipe Hands initialized (Tasks API - skeleton detection with model: {model_path})")
                    else:
                        logger.error(f"MediaPipe model file not found at {model_path}!")
                        logger.error("Run: mkdir -p models && cd models && curl -L -o hand_landmarker.task https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task")
                        self.use_mediapipe = False
                except Exception as e:
                    logger.error(f"Failed to initialize MediaPipe Hands (Tasks): {e}")
                    import traceback
                    traceback.print_exc()
                    self.use_mediapipe = False
        else:
            logger.warning("MediaPipe not available - using OpenCV skin color detection (less accurate)")
            self.use_mediapipe = False
        
        # Camera frame for preview
        self.current_frame = None
        self.frame_lock = threading.Lock()
        
        # Lock for thread safety
        self.lock = threading.Lock()
        
        # LED control mapping
        self.led_colors = None  # Will be set by external control
    
    def start(self):
        """Start camera and detection thread."""
        if self.running:
            logger.warning("Hand detector already running")
            return False
        
        # Can work with or without MediaPipe (uses OpenCV fallback)
        
        try:
            self.cap = cv2.VideoCapture(self.camera_index)
            if not self.cap.isOpened():
                logger.error(f"Failed to open camera {self.camera_index}")
                return False
            
            # Set camera properties
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            self.cap.set(cv2.CAP_PROP_FPS, 30)
            
            self.running = True
            self.detection_thread = threading.Thread(target=self._detection_loop, daemon=True)
            self.detection_thread.start()
            
            logger.info(f"Hand detector started (camera {self.camera_index})")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start hand detector: {e}")
            return False
    
    def stop(self):
        """Stop camera and detection."""
        self.running = False
        if self.detection_thread:
            self.detection_thread.join(timeout=2.0)
        
        if self.cap:
            self.cap.release()
        
        if self.hands:
            self.hands.close()
        
        logger.info("Hand detector stopped")
    
    def _fade_out_hand(self):
        """Fade out hand detection after timeout."""
        if self.last_detection_time and (time.time() - self.last_detection_time) > 0.5:
            self.hand_detected = False
            self.hand_position = None
            self.hand_landmarks = None
            self.hands_landmarks = []
            # Clear position history when hand is lost
            self.position_history.clear()
            self.last_smoothed_x = None
            self.pinch_history.clear()
            self.last_pinch_distance = 1.0
            self.color_transition_timer = 0.0
            self.color_transition_progress = 0.0
            self.current_color_hue = 0.0
            self.target_color_hue = 0.0
            self.smoothed_pinch_display = 1.0
            self.pinch_history.clear()
            self.last_hand_position = None
            self.hand_velocity = 0.0
            self.fist_timer = 0.0
            self.blink_phase = 0.0
    
    def _detect_hand_opencv(self, frame: np.ndarray, annotated_frame: np.ndarray) -> Dict:
        """
        Detect hand using OpenCV skin color detection with improved stability.
        
        Returns:
            Dict with 'detected', 'x', 'y', 'z' or None
        """
        try:
            # Convert to HSV for better skin color detection
            hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
            
            # Define skin color range in HSV (wider range for better detection)
            lower_skin1 = np.array([0, 20, 70], dtype=np.uint8)
            upper_skin1 = np.array([20, 255, 255], dtype=np.uint8)
            lower_skin2 = np.array([170, 20, 70], dtype=np.uint8)
            upper_skin2 = np.array([180, 255, 255], dtype=np.uint8)
            
            # Create masks for skin color (two ranges for better coverage)
            mask1 = cv2.inRange(hsv, lower_skin1, upper_skin1)
            mask2 = cv2.inRange(hsv, lower_skin2, upper_skin2)
            mask = cv2.bitwise_or(mask1, mask2)
            
            # Apply Gaussian blur to reduce noise
            mask = cv2.GaussianBlur(mask, (5, 5), 0)
            
            # Apply morphological operations to clean up
            kernel = np.ones((7, 7), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
            mask = cv2.morphologyEx(mask, cv2.MORPH_DILATE, kernel)
            
            # Find contours
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            if not contours:
                return {'detected': False}
            
            # Find largest contour (likely hand)
            largest_contour = max(contours, key=cv2.contourArea)
            area = cv2.contourArea(largest_contour)
            
            # Filter by area (hand should be reasonably large, but not too large)
            frame_height, frame_width = frame.shape[:2]
            min_area = max(2000, (frame_width * frame_height) * 0.01)  # At least 1% of frame
            max_area = (frame_width * frame_height) * 0.5  # Max 50% of frame
            
            if area < min_area or area > max_area:
                return {'detected': False}
            
            # Get centroid with more stable calculation
            M = cv2.moments(largest_contour)
            if M["m00"] != 0 and M["m00"] > 100:  # Ensure valid moment
                cx = int(M["m10"] / M["m00"])
                cy = int(M["m01"] / M["m00"])
                
                # Draw on annotated frame
                cv2.drawContours(annotated_frame, [largest_contour], -1, (0, 255, 0), 3)
                cv2.circle(annotated_frame, (cx, cy), 15, (0, 255, 0), -1)
                cv2.putText(annotated_frame, f"Area: {int(area)}", (cx - 50, cy - 20),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                
                # Normalize position (0-1) with bounds checking
                x_norm = max(0, min(1, cx / frame_width))
                y_norm = max(0, min(1, cy / frame_height))
                
                # Estimate depth based on area (larger = closer, normalized)
                area_ratio = area / (frame_width * frame_height)
                z_norm = -0.2 * min(1.0, area_ratio * 10)  # Deeper when closer
                
                return {
                    'detected': True,
                    'x': x_norm,
                    'y': y_norm,
                    'z': z_norm
                }
            
            return {'detected': False}
            
        except Exception as e:
            logger.debug(f"Error in OpenCV hand detection: {e}")
            return {'detected': False}
    
    def _detection_loop(self):
        """Main detection loop running in background thread."""
        while self.running:
            try:
                ret, frame = self.cap.read()
                if not ret:
                    logger.warning("Failed to read frame from camera")
                    time.sleep(0.1)
                    continue
                
                # Flip frame horizontally for mirror effect
                frame = cv2.flip(frame, 1)
                
                # Draw hand landmarks on frame
                annotated_frame = frame.copy()
                results = None
                
                if self.use_mediapipe:
                    if self.hands:  # Old API (solutions)
                        # Old API (solutions) - BEST!
                        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        results = self.hands.process(rgb_frame)
                        if results.multi_hand_landmarks:
                            for hand_landmarks in results.multi_hand_landmarks:
                                # Draw landmarks
                                self.mp_drawing.draw_landmarks(
                                    annotated_frame,
                                    hand_landmarks,
                                    self.mp_hands.HAND_CONNECTIONS,
                                    self.mp_drawing_styles.get_default_hand_landmarks_style(),
                                    self.mp_drawing_styles.get_default_hand_connections_style()
                                )
                    elif self.hand_landmarker:  # New Tasks API
                        # New Tasks API - uses hand_landmarker
                        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
                        timestamp_ms = int(time.time() * 1000)
                        detection_result = self.hand_landmarker.detect_for_video(mp_image, timestamp_ms)
                        
                        # Convert to old API format for compatibility with rest of code
                        class FakeResults:
                            def __init__(self, landmarks_list):
                                self.multi_hand_landmarks = landmarks_list if landmarks_list else []
                        
                        if detection_result.hand_landmarks:
                            # Convert to format compatible with old code
                            landmarks_list = []
                            for landmarks in detection_result.hand_landmarks:
                                # Convert NormalizedLandmark list to HandLandmarks format
                                class FakeHandLandmarks:
                                    def __init__(self, landmarks):
                                        self.landmark = landmarks
                                landmarks_list.append(FakeHandLandmarks(landmarks))
                            
                            results = FakeResults(landmarks_list)
                            
                            # Draw landmarks manually (Tasks API doesn't have drawing utils)
                            h, w = frame.shape[:2]
                            for hand_landmarks in detection_result.hand_landmarks:
                                # Draw connections (simplified - just main points)
                                points = []
                                for landmark in hand_landmarks:
                                    x = int(landmark.x * w)
                                    y = int(landmark.y * h)
                                    points.append((x, y))
                                    cv2.circle(annotated_frame, (x, y), 5, (0, 255, 0), -1)
                                
                                # Draw some key connections
                                if len(points) >= 5:
                                    # Thumb tip to index tip
                                    cv2.line(annotated_frame, points[4], points[8], (0, 255, 0), 2)
                                    # Index tip to middle tip
                                    if len(points) >= 9:
                                        cv2.line(annotated_frame, points[8], points[12], (0, 255, 0), 2)
                        else:
                            results = FakeResults([])
                else:
                    # Use OpenCV skin color detection
                    results = self._detect_hand_opencv(frame, annotated_frame)
                
                # Update frame for preview
                with self.frame_lock:
                    self.current_frame = annotated_frame
                
                # Update hand position
                with self.lock:
                    if results:
                        if self.use_mediapipe:
                            # MediaPipe results (skeleton detection - much better!)
                            if results.multi_hand_landmarks and len(results.multi_hand_landmarks) > 0:
                                # Store all hands
                                self.hands_landmarks = list(results.multi_hand_landmarks)  # All detected hands
                                self.hand_detected = True
                                self.last_detection_time = time.time()
                                
                                # Legacy: first hand for backward compatibility
                                hand_landmarks = results.multi_hand_landmarks[0]
                                self.hand_landmarks = hand_landmarks
                                
                                # Get index finger tip (landmark 8 in MediaPipe) - for legacy position
                                if self.mp_hands and hasattr(self.mp_hands, 'HandLandmark'):
                                    # Old API (solutions) - use HandLandmark enum
                                    index_tip = hand_landmarks.landmark[self.mp_hands.HandLandmark.INDEX_FINGER_TIP]
                                else:
                                    # New Tasks API - landmarks are already a list, index 8 is INDEX_FINGER_TIP
                                    landmarks = hand_landmarks.landmark
                                    if isinstance(landmarks, list) and len(landmarks) > 8:
                                        index_tip = landmarks[8]  # INDEX_FINGER_TIP
                                    else:
                                        # Fallback to first landmark
                                        index_tip = landmarks[0] if isinstance(landmarks, list) else landmarks
                                
                                # Normalized position (0-1) - legacy for first hand
                                # Note: MediaPipe coordinates are already normalized
                                raw_position = (
                                    index_tip.x,  # X: 0 (left) to 1 (right)
                                    index_tip.y,  # Y: 0 (top) to 1 (bottom)
                                    index_tip.z   # Z: depth (negative = closer to camera)
                                )
                                
                                # Apply smoothing to reduce flickering
                                self.hand_position = self._smooth_position(raw_position)
                            else:
                                self._fade_out_hand()
                        else:
                            # OpenCV fallback (dict with 'x', 'y', 'detected')
                            if results.get('detected'):
                                self.hand_detected = True
                                self.last_detection_time = time.time()
                                raw_position = (
                                    results['x'],
                                    results['y'],
                                    results.get('z', 0.0)
                                )
                                # Apply smoothing
                                self.hand_position = self._smooth_position(raw_position)
                            else:
                                self._fade_out_hand()
                    else:
                        self._fade_out_hand()
                
                # Small delay to prevent CPU overload
                time.sleep(0.033)  # ~30 FPS
                
            except Exception as e:
                logger.error(f"Error in detection loop: {e}")
                time.sleep(0.1)
    
    def _smooth_position(self, new_position: Tuple[float, float, float]) -> Tuple[float, float, float]:
        """
        Smooth hand position using moving average to reduce flickering.
        
        Args:
            new_position: New (x, y, z) position
            
        Returns:
            Smoothed (x, y, z) position
        """
        # Add new position to history
        self.position_history.append(new_position)
        
        # Keep only last N positions
        if len(self.position_history) > self.smoothing_window:
            self.position_history.pop(0)
        
        # Use weighted average (more weight to recent positions, but still smooth)
        # This gives better response while reducing flickering
        if len(self.position_history) == 1:
            return new_position
        
        # Weighted average: recent positions have more weight
        weights = []
        total_weight = 0
        for i in range(len(self.position_history)):
            # Linear weights: most recent = highest weight
            weight = i + 1
            weights.append(weight)
            total_weight += weight
        
        # Calculate weighted average
        avg_x = sum(p[0] * w for p, w in zip(self.position_history, weights)) / total_weight
        avg_y = sum(p[1] * w for p, w in zip(self.position_history, weights)) / total_weight
        avg_z = sum(p[2] * w for p, w in zip(self.position_history, weights)) / total_weight
        
        # More smoothing for X position to reduce jumping
        if self.last_smoothed_x is not None:
            # Exponential smoothing: 0.75 weight to old value, 0.25 to new value (smoother X)
            smoothing_factor = 0.75
            avg_x = smoothing_factor * self.last_smoothed_x + (1 - smoothing_factor) * avg_x
        
        self.last_smoothed_x = avg_x
        
        return (avg_x, avg_y, avg_z)
    
    def _smooth_pinch(self, new_pinch: float) -> float:
        """
        Smooth pinch distance for smooth color transitions.
        
        Args:
            new_pinch: New pinch distance value (0-1)
            
        Returns:
            Smoothed pinch distance
        """
        # No smoothing when pinched (pinch < 0.3) - instant response, no blur
        if new_pinch < 0.3:
            self.pinch_history.clear()
            return new_pinch
        
        # Minimal smoothing only when spread - just use last 2-3 values
        self.pinch_history.append(new_pinch)
        
        # Keep only last 3 values (much less blur - almost real-time)
        if len(self.pinch_history) > 3:
            self.pinch_history.pop(0)
        
        if len(self.pinch_history) == 1:
            return new_pinch
        
        # Very simple average with just 2-3 recent values (almost no blur)
        avg_pinch = sum(self.pinch_history) / len(self.pinch_history)
        return avg_pinch
    
    def _is_finger_up(self, landmarks, finger_tip_idx: int, finger_pip_idx: int) -> bool:
        """
        Check if a finger is extended (up).
        
        Args:
            landmarks: Hand landmarks
            finger_tip_idx: Index of finger tip landmark
            finger_pip_idx: Index of finger PIP (proximal interphalangeal) joint
            
        Returns:
            True if finger is up, False otherwise
        """
        try:
            if self.mp_hands and hasattr(self.mp_hands, 'HandLandmark'):
                tip = landmarks.landmark[finger_tip_idx]
                pip = landmarks.landmark[finger_pip_idx]
            else:
                landmarks_list = landmarks.landmark if hasattr(landmarks, 'landmark') else landmarks
                if isinstance(landmarks_list, list) and len(landmarks_list) > max(finger_tip_idx, finger_pip_idx):
                    tip = landmarks_list[finger_tip_idx]
                    pip = landmarks_list[finger_pip_idx]
                else:
                    return False
            
            # Finger is up if tip Y is lower (higher in screen coords) than PIP
            return tip.y < pip.y
        except:
            return False
    
    def _process_single_hand_landmarks(self, hand_landmarks, hand_idx: int = 0) -> Optional[Dict]:
        """
        Process single hand landmarks and extract position, gestures, and orientation.
        
        Args:
            hand_landmarks: MediaPipe hand landmarks for one hand
            hand_idx: Index of hand (0 or 1)
            
        Returns:
            Dict with hand data: x, y, z, fingers, pinch_distance, palm_front, gestures, etc.
        """
        # Extract finger positions and detect fingers
        if self.mp_hands and hasattr(self.mp_hands, 'HandLandmark'):
            HL = self.mp_hands.HandLandmark
            thumb_up = hand_landmarks.landmark[HL.THUMB_TIP].x > hand_landmarks.landmark[HL.THUMB_IP].x
            index_up = self._is_finger_up(hand_landmarks, HL.INDEX_FINGER_TIP, HL.INDEX_FINGER_PIP)
            middle_up = self._is_finger_up(hand_landmarks, HL.MIDDLE_FINGER_TIP, HL.MIDDLE_FINGER_PIP)
            ring_up = self._is_finger_up(hand_landmarks, HL.RING_FINGER_TIP, HL.RING_FINGER_PIP)
            pinky_up = self._is_finger_up(hand_landmarks, HL.PINKY_TIP, HL.PINKY_PIP)
            
            thumb_tip = hand_landmarks.landmark[HL.THUMB_TIP]
            index_tip = hand_landmarks.landmark[HL.INDEX_FINGER_TIP]
            
            # Detect palm orientation
            wrist = hand_landmarks.landmark[HL.WRIST]
            middle_mcp = hand_landmarks.landmark[HL.MIDDLE_FINGER_MCP]
            palm_front = middle_mcp.y < wrist.y
            
            # Get position from index finger tip
            x = index_tip.x
            y = index_tip.y
            z = index_tip.z
        else:
            # New Tasks API
            landmarks_list = hand_landmarks.landmark if hasattr(hand_landmarks, 'landmark') else hand_landmarks
            if isinstance(landmarks_list, list) and len(landmarks_list) > 20:
                thumb_tip = landmarks_list[4]
                thumb_ip = landmarks_list[3]
                thumb_up = thumb_tip.x > thumb_ip.x
                index_up = self._is_finger_up(hand_landmarks, 8, 6)
                middle_up = self._is_finger_up(hand_landmarks, 12, 10)
                ring_up = self._is_finger_up(hand_landmarks, 16, 14)
                pinky_up = self._is_finger_up(hand_landmarks, 20, 18)
                index_tip = landmarks_list[8]
                
                wrist = landmarks_list[0]
                middle_mcp = landmarks_list[9]
                palm_front = middle_mcp.y < wrist.y
                
                x = index_tip.x
                y = index_tip.y
                z = index_tip.z
            else:
                return None
        
        finger_count = sum([thumb_up, index_up, middle_up, ring_up, pinky_up])
        
        # Calculate pinch distance
        # Normalize distance between thumb and index tip to 0-1 range
        # 0 = pinched (small distance), 1 = spread (large distance)
        raw_pinch_distance = 1.0
        if thumb_tip and index_tip:
            dx = thumb_tip.x - index_tip.x
            dy = thumb_tip.y - index_tip.y
            dz = thumb_tip.z - index_tip.z if hasattr(thumb_tip, 'z') and hasattr(index_tip, 'z') else 0
            distance = (dx*dx + dy*dy + dz*dz) ** 0.5
            # Normalize: map typical range 0.02 (pinched) to 0.25 (spread) to 0-1
            min_pinch_dist = 0.02  # Minimum distance when pinched
            max_pinch_dist = 0.25  # Maximum distance when spread
            normalized = (distance - min_pinch_dist) / (max_pinch_dist - min_pinch_dist)
            raw_pinch_distance = max(0.0, min(1.0, normalized))  # Clamp to 0-1
        
        # Detect gestures (only when palm back)
        is_fist = False
        is_peace = False
        if not palm_front:
            is_fist = (finger_count == 0)
            is_peace = index_up and middle_up and (not thumb_up) and (not ring_up) and (not pinky_up)
        
        # Use simplified pinch (no per-hand smoothing for now)
        pinch_distance = raw_pinch_distance
        
        return {
            'x': x,
            'y': y,
            'z': z,
            'fingers': finger_count,
            'pinch_distance': pinch_distance,
            'palm_front': palm_front,
            'is_fist': is_fist,
            'is_peace': is_peace,
            'hand_idx': hand_idx,
        }
    
    def get_hand_position(self) -> Optional[Dict]:
        """
        Get current hand position with finger gestures - supports multiple hands.
        
        Returns:
            Dict with 'detected': True/False, and 'hands': list of hand data dicts.
            Each hand dict contains: 'x', 'y', 'z', 'fingers', 'pinch_distance', 
            'palm_front', 'is_fist', 'is_peace', etc.
            For backward compatibility, if only one hand, also includes top-level 'x', 'y', 'z', etc.
        """
        with self.lock:
            if self.hand_detected and len(self.hands_landmarks) > 0:
                # Process all detected hands
                hands_data = []
                for hand_idx, hand_landmarks in enumerate(self.hands_landmarks):
                    hand_data = self._process_single_hand_landmarks(hand_landmarks, hand_idx)
                    if hand_data:
                        hands_data.append(hand_data)
                
                if not hands_data:
                    return {'detected': False}
                
                # Update global timers using first hand (simplified - TODO: per-hand timers)
                first_hand = hands_data[0]
                
                # Update global timers for first hand (for backward compatibility)
                if self.last_hand_position is not None:
                    dx = first_hand['x'] - self.last_hand_position[0]
                    dy = first_hand['y'] - self.last_hand_position[1]
                    dz = first_hand['z'] - self.last_hand_position[2]
                    
                    # Calculate hand velocity for ICU mode wave detection
                    velocity = (dx*dx + dy*dy + dz*dz) ** 0.5
                    self.hand_velocity = velocity * 30.0  # Scale for compatibility
                    
                    # Detect "waving" gesture for ICU mode (rapid movement)
                    # Lower threshold for easier detection: velocity > 0.08 indicates fast movement (waving)
                    if velocity > 0.08 and self.last_icu_velocity <= 0.08:
                        # Wave detected! Start ICU animation
                        self.icu_active = True
                        self.icu_wave_progress = [0.0, 0.0, 0.0]  # Reset waves
                        self.icu_splash_progress = 0.0  # Reset splash
                        self.icu_gradient_phase = 0.0  # Reset gradient
                        logger.info(f"ICU: Wave detected! Starting animation (velocity: {velocity:.3f})")
                    
                    self.last_icu_velocity = velocity
                else:
                    self.last_icu_velocity = 0.0
                
                # Update ICU animation state if active (only when hand detected)
                if self.icu_active:
                    self._update_icu_animation()
                
                # Update last position for next frame
                self.last_hand_position = (first_hand['x'], first_hand['y'], first_hand['z'])
                
                # Update global fist timer (for first hand)
                if first_hand['is_fist']:
                    self.fist_timer = min(1.0, self.fist_timer + 0.15)
                    self.blink_phase += 0.4
                else:
                    self.fist_timer = max(0.0, self.fist_timer - 0.08)
                if not first_hand['is_fist']:
                    self.blink_phase += 0.1
                
                # Update global pinch velocity and explosion timer (for first hand)
                raw_pinch = first_hand['pinch_distance']
                if self.last_pinch_distance == 1.0:
                    self.last_pinch_distance = raw_pinch
                    pinch_velocity = 0.0
                else:
                    pinch_velocity = raw_pinch - self.last_pinch_distance
                    self.last_pinch_distance = raw_pinch
                
                if pinch_velocity > 0.35:
                    # Fast pinch expansion detected - trigger color transition
                    self.color_transition_timer = 1.0  # Start transition
                    self.color_transition_progress = 0.0  # Reset progress
                    # Set new target color (random hue shift)
                    import random
                    self.target_color_hue = (self.current_color_hue + random.uniform(0.2, 0.8)) % 1.0
                    logger.info(f"Color transition triggered! Current: {self.current_color_hue:.2f}, Target: {self.target_color_hue:.2f}")
                elif self.color_transition_timer > 0:
                    # Update transition progress
                    self.color_transition_progress += 0.05  # Smooth transition speed
                    if self.color_transition_progress >= 1.0:
                        # Transition complete - update current color
                        self.current_color_hue = self.target_color_hue
                        self.color_transition_progress = 0.0
                    # Fade out timer
                    self.color_transition_timer = max(0.0, self.color_transition_timer - 0.02)
                
                # Add global timers to each hand (shared for now)
                for hand_data in hands_data:
                    hand_data['color_transition_timer'] = self.color_transition_timer
                    hand_data['color_transition_progress'] = self.color_transition_progress
                    hand_data['current_color_hue'] = self.current_color_hue
                    hand_data['target_color_hue'] = self.target_color_hue
                    hand_data['fist_timer'] = self.fist_timer
                    hand_data['blink_phase'] = self.blink_phase
                    hand_data['hand_velocity'] = self.hand_velocity
                
                # Return dict with hands list
                result = {
                    'detected': True,
                    'hands': hands_data,
                }
                
                # Backward compatibility: add first hand data at top level
                if len(hands_data) > 0:
                    first = hands_data[0]
                    result.update({
                        'x': first['x'],
                        'y': first['y'],
                        'z': first['z'],
                        'fingers': first['fingers'],
                        'pinch_distance': first['pinch_distance'],
                        'palm_front': first['palm_front'],
                        'is_fist': first['is_fist'],
                        'is_peace': first['is_peace'],
                        'color_transition_timer': first['color_transition_timer'],
                        'color_transition_progress': first['color_transition_progress'],
                        'current_color_hue': first['current_color_hue'],
                        'target_color_hue': first['target_color_hue'],
                        'fist_timer': first['fist_timer'],
                        'blink_phase': first['blink_phase'],
                        'hand_velocity': first['hand_velocity'],
                        # ICU mode state
                        'icu_active': self.icu_active,
                        'icu_wave_progress': self.icu_wave_progress.copy(),
                        'icu_splash_progress': self.icu_splash_progress,
                        'icu_gradient_phase': self.icu_gradient_phase,
                    })
                
                return result
            
            return {'detected': False}
    
    def _update_icu_animation(self):
        """Update ICU animation state (can be called even without hand detection)."""
        if self.icu_active:
            # Update wave progress (waves flow from base to apex)
            all_waves_complete = True
            for i in range(3):
                if self.icu_wave_progress[i] < 1.0:
                    self.icu_wave_progress[i] += self.icu_wave_speed
                    self.icu_wave_progress[i] = min(1.0, self.icu_wave_progress[i])
                    all_waves_complete = False
            
            # When all waves reach apex, start splash
            if all_waves_complete and self.icu_splash_progress < 1.0:
                self.icu_splash_progress += self.icu_splash_speed
                self.icu_splash_progress = min(1.0, self.icu_splash_progress)
            
            # After splash, start flowing gradient
            if self.icu_splash_progress >= 1.0:
                self.icu_gradient_phase += self.icu_gradient_speed
                if self.icu_gradient_phase >= 1.0:
                    self.icu_gradient_phase = 0.0  # Loop gradient
    
    def get_frame(self) -> Optional[np.ndarray]:
        """Get current camera frame with annotations."""
        with self.frame_lock:
            if self.current_frame is not None:
                return self.current_frame.copy()
            return None
    
    def is_detected(self) -> bool:
        """Check if hand is currently detected."""
        with self.lock:
            return self.hand_detected
    
    def map_to_led_colors(self, total_leds: int, hand_pos: Dict) -> List[Tuple[int, int, int]]:
        """
        Map hand position to LED colors - creates bright spots on each segment simultaneously.
        Supports multiple hands - combines effects from all hands.
        
        Each segment gets a bright spot at the same relative position (e.g., 50% = middle of each segment).
        
        Args:
            total_leds: Total number of LEDs
            hand_pos: Hand position dict with 'detected', 'hands' (list), or legacy format with 'x', 'y', 'z'
            
        Returns:
            List of (r, g, b) tuples for each LED
        """
        # Check if ICU mode is active
        control_mode = hand_pos.get('control_mode', 'freemode')
        if control_mode == 'icu':
            return self._map_icu_colors(total_leds, hand_pos)
        
        if not hand_pos.get('detected'):
            # No hand - return black
            return [(0, 0, 0)] * total_leds
        
        # Check if we have multiple hands
        hands_list = hand_pos.get('hands', [])
        if not hands_list:
            # Legacy format - single hand at top level
            hands_list = [hand_pos]
        
        # Initialize all LEDs to black
        colors = [(0, 0, 0)] * total_leds
        
        # Get color mode from frontend (defaults to 0 if not provided) - shared for all hands
        color_mode = hand_pos.get('color_mode', 0)  # Color mode (0-5) - controlled by frontend
        
        # Process each hand and combine effects (additive blending)
        for hand_data in hands_list:
            x = hand_data['x']  # 0-1 (left-right) - not used for control
            y = hand_data['y']  # 0-1 (top-bottom) - controls position along segment (CHANGED from X)
            z = hand_data['z']  # depth - controls brightness (0 = close = bright, 1 = far = dim)
            
            # Get hand-specific data
            palm_front = hand_data.get('palm_front', True)  # True if palm towards camera
            pinch_distance = hand_data.get('pinch_distance', 1.0)  # 0 = pinched, 1 = spread (only used when palm_front)
            
            # Get new gesture data (only active when palm_back)
            is_fist = hand_data.get('is_fist', False)  # Fist gesture for blinking
            is_peace = hand_data.get('is_peace', False)  # V/peace gesture for spiral effect
            fist_timer = hand_data.get('fist_timer', 0.0)  # Blinking intensity
            blink_phase = hand_data.get('blink_phase', 0.0)  # Blinking phase
            hand_velocity = hand_data.get('hand_velocity', 0.0)  # Movement speed for trail effect
            color_transition_timer = hand_data.get('color_transition_timer', 0.0)  # Color transition timer
            color_transition_progress = hand_data.get('color_transition_progress', 0.0)  # Transition progress (0-1)
            current_color_hue = hand_data.get('current_color_hue', 0.0)  # Current color hue (0-1)
            target_color_hue = hand_data.get('target_color_hue', 0.0)  # Target color hue (0-1)
            
            # Define segments: (start_index, length)
            segments = [
                (0, 32),   # Segment 0: LEDs 0-31 (v0 → apex)
                (32, 33),  # Segment 1: LEDs 32-64 (apex → v1 → mid_v1_v2, REVERSED in WLED config)
                (65, 33),  # Segment 2: LEDs 65-97 (v2 → mid_v2_v0 → apex)
            ]
            
            # Pinch controls spot size ONLY when palm is front (palm towards camera)
            # When palm is back, use fixed medium size
            if palm_front:
                # Pinch: 0 (pinched) = tiny (1 LED), 1 (spread) = large (15 LEDs)
                # Use cubic curve for even more dramatic changes in both directions
                spot_radius = int(1 + (pinch_distance ** 3) * 14)  # 1-15 LEDs radius
            else:
                # Palm back - gestures mode, use fixed medium size
                spot_radius = 8  # Fixed medium size when using gestures
            
            # Z (depth) controls brightness: close (z=0) = bright, far (z=1) = dim
            base_brightness = 1.0 - (z * 0.6)  # Range: 1.0 (close) to 0.4 (far)
            
            # Fist gesture adds blinking effect
            if is_fist and fist_timer > 0.05:  # Lower threshold for faster response
                # Blinking: sin wave modulates brightness
                blink_factor = (np.sin(blink_phase) + 1.0) / 2.0  # 0-1
                blink_intensity = 0.2 + (blink_factor * 0.8)  # Blink between 20% and 100% (more dramatic)
                brightness = base_brightness * blink_intensity
            else:
                brightness = base_brightness
            
            import colorsys
            
            # Temporary colors for this hand (will be added to main colors)
            hand_colors = [(0, 0, 0)] * total_leds
            
            # Create bright spot on each segment at the same relative position
            for seg_idx, (seg_start, seg_length) in enumerate(segments):
                # Use Y position to control LED position along segment (inverted: up = up, down = down)
                relative_pos = 1.0 - y  # Inverted Y: hand up (y=0) = LEDs up (pos=1), hand down (y=1) = LEDs down (pos=0)
                
                # Map relative position (0-1) to LED index within this segment
                local_target_idx = int(relative_pos * (seg_length - 1))
                local_target_idx = max(0, min(seg_length - 1, local_target_idx))
                
                # Segment 1 (index 1) - reverse direction of effect (when hand goes up, light goes down on this segment)
                if seg_idx == 1:
                    local_target_idx = seg_length - 1 - local_target_idx
                
                # Light up LEDs around target position in this segment
                for local_idx in range(seg_length):
                    global_idx = seg_start + local_idx
                    if global_idx >= total_leds:
                        continue
                    
                    # Calculate distance from this LED to target position
                    distance = abs(local_idx - local_target_idx)
                    
                    # Check if within normal spot
                    in_spot = distance <= spot_radius
                    
                    if in_spot:
                        # Calculate position along segment for gradient (0-1 within segment)
                        # Segment 1: gradient from apex (0) down, so reverse gradient_pos
                        if seg_idx == 1:
                            gradient_pos = (seg_length - 1 - local_idx) / max(1, seg_length - 1)
                        else:
                            gradient_pos = local_idx / max(1, seg_length - 1)
                        
                        # Create gradient color based on position along segment
                        if color_mode == 0:
                            # Rainbow gradient along segment with color transition
                            if color_transition_timer > 0:
                                # During transition: interpolate between current and target hue
                                transition_hue = current_color_hue + (target_color_hue - current_color_hue) * color_transition_progress
                                # Add segment gradient on top for smooth variation
                                base_hue = (transition_hue + gradient_pos * 0.3) % 1.0
                            else:
                                # Normal rainbow gradient using current hue as base
                                base_hue = (current_color_hue + gradient_pos * 0.5) % 1.0
                            hue = int(base_hue * 360) % 360
                            saturation = 1.0
                        elif color_mode == 1:
                            hue = 0  # Red
                            saturation = 1.0
                        elif color_mode == 2:
                            hue = 120  # Green
                            saturation = 1.0
                        elif color_mode == 3:
                            hue = 240  # Blue
                            saturation = 1.0
                        elif color_mode == 4:
                            hue = 0  # White
                            saturation = 0.0
                        elif color_mode == 5:
                            hue = 180  # Cyan
                            saturation = 1.0
                        
                        r_base, g_base, b_base = colorsys.hsv_to_rgb(hue / 360, saturation, 1.0)
                        
                        # Calculate fade based on distance
                        fade = 1.0 - (distance / spot_radius) * 0.8  # Fade from 1.0 to 0.2
                        fade = max(0.0, min(1.0, fade))
                        
                        # Apply brightness from Z position and fist blinking
                        fade *= brightness
                        
                        # Peace gesture (V) adds spiral rotation effect
                        if is_peace:
                            # Rotate hue based on position and time for spiral effect (more pronounced)
                            spiral_rotation = (gradient_pos * 3.0 + blink_phase * 0.8) % 1.0  # Faster, more visible rotation
                            if color_mode == 0:  # Only in rainbow mode
                                hue = int((hue + spiral_rotation * 360) % 360)
                                r_base, g_base, b_base = colorsys.hsv_to_rgb(hue / 360, saturation, 1.0)
                            else:
                                # In other modes, shift hue anyway for visible effect
                                hue_shift = int(spiral_rotation * 60)  # Smaller shift in non-rainbow modes
                                temp_hue = (hue + hue_shift) % 360
                                r_base, g_base, b_base = colorsys.hsv_to_rgb(temp_hue / 360, saturation, 1.0)
                        
                        # High velocity adds trail effect (fade based on distance from center)
                        trail_intensity = 0.0
                        if hand_velocity > 0.5:  # Fast movement threshold
                            # Create trailing effect - LEDs further from center fade more
                            trail_distance = distance / max(1, spot_radius * 2)
                            trail_intensity = max(0.0, 1.0 - trail_distance) * min(1.0, hand_velocity / 2.0)
                            fade = max(fade, trail_intensity * 0.4)  # Add trail glow
                        
                        hand_colors[global_idx] = (
                            int(r_base * 255 * fade),
                            int(g_base * 255 * fade),
                            int(b_base * 255 * fade)
                        )
            
            # Color transition effect is now integrated into main spot rendering above
            # No separate wave effect needed - smooth color transition replaces explosion
                
            # Add this hand's colors to main colors (additive blending)
            for i in range(total_leds):
                r_hand, g_hand, b_hand = hand_colors[i]
                r_main, g_main, b_main = colors[i]
                colors[i] = (
                    min(255, r_main + r_hand),
                    min(255, g_main + g_hand),
                    min(255, b_main + b_hand)
                )
        
        return colors
    
    def _map_icu_colors(self, total_leds: int, hand_pos: Dict) -> List[Tuple[int, int, int]]:
        """
        Map ICU mode animation to LED colors.
        Creates waves flowing from base vertices to apex, then splash, then flowing gradient.
        
        Args:
            total_leds: Total number of LEDs
            hand_pos: Dict with ICU animation state
            
        Returns:
            List of (r, g, b) tuples for each LED
        """
        import colorsys
        
        # Initialize all LEDs to black
        colors = [(0, 0, 0)] * total_leds
        
        # Get ICU animation state
        icu_active = hand_pos.get('icu_active', False)
        icu_wave_progress = hand_pos.get('icu_wave_progress', [0.0, 0.0, 0.0])
        icu_splash_progress = hand_pos.get('icu_splash_progress', 0.0)
        icu_gradient_phase = hand_pos.get('icu_gradient_phase', 0.0)
        
        # Only show animation if icu_active is True (triggered by wave gesture)
        if not icu_active:
            return colors  # Return black if animation not started
        
        # Define segments matching geometry
        segments = [
            (0, 32),   # Segment 0: LEDs 0-31 (v0 → apex)
            (32, 33),  # Segment 1: LEDs 32-64 (apex → v1 → mid_v1_v2, REVERSED in WLED)
            (65, 33),  # Segment 2: LEDs 65-97 (mid_v1_v2 → v2 → apex)
        ]
        
        # Map base vertices to segments:
        # Wave 0 starts from v0 (base of segment 0)
        # Wave 1 starts from v1 (base of segment 1, but segment 1 is reversed, so it's at the end)
        # Wave 2 starts from v2 (base of segment 2)
        
        # Phase 1: Waves flowing from base to apex
        if icu_splash_progress < 0.1:  # Start splash when waves are almost done
            for seg_idx, (seg_start, seg_length) in enumerate(segments):
                wave_progress = icu_wave_progress[seg_idx]
                
                # Calculate wave position along segment (0 = base, 1 = apex)
                # For segment 1 (reversed), we need to reverse the progress
                if seg_idx == 1:
                    # Segment 1 is reversed: base is at the END (LED 64), apex is at START (LED 32)
                    wave_pos = 1.0 - wave_progress  # Reverse: progress 0 = end (base), progress 1 = start (apex)
                else:
                    # Segments 0 and 2: base is at START, apex is at END
                    wave_pos = wave_progress  # progress 0 = start (base), progress 1 = end (apex)
                
                # Create wave with gradient
                wave_width = 0.15  # Width of wave (15% of segment)
                for local_idx in range(seg_length):
                    global_idx = seg_start + local_idx
                    if global_idx >= total_leds:
                        continue
                    
                    # Position along segment (0-1)
                    if seg_idx == 1:
                        # Segment 1 reversed
                        led_pos = (seg_length - 1 - local_idx) / max(1, seg_length - 1)
                    else:
                        led_pos = local_idx / max(1, seg_length - 1)
                    
                    # Distance from wave center
                    distance = abs(led_pos - wave_pos)
                    
                    # Create wave with gradient (bright at center, fading at edges)
                    if distance < wave_width:
                        # Inside wave
                        intensity = 1.0 - (distance / wave_width)  # 1.0 at center, 0.0 at edge
                        intensity = max(0.0, min(1.0, intensity))
                        
                        # Gradient color based on position along segment
                        gradient_pos = led_pos
                        hue = int(gradient_pos * 360) % 360  # Full rainbow cycle
                        saturation = 1.0
                        value = intensity * 0.8  # Slightly dimmer for better visibility
                        
                        r, g, b = colorsys.hsv_to_rgb(hue / 360.0, saturation, value)
                        # Make sure colors are bright enough
                        r = max(50, int(r * 255))  # Minimum brightness
                        g = max(50, int(g * 255))
                        b = max(50, int(b * 255))
                        colors[global_idx] = (r, g, b)
        
        # Phase 2: Splash at apex
        if icu_splash_progress > 0.0:
            splash_intensity = min(1.0, icu_splash_progress * 2.0)  # Faster fade-in
            if icu_splash_progress < 1.0:
                # Splash expanding from apex
                splash_radius = int(icu_splash_progress * 20)  # Expand up to 20 LEDs
                
                # Find apex LEDs (end of segments 0 and 2, start of segment 1)
                apex_leds = [31, 32, 97]  # Apex LEDs for each segment
                
                for apex_led in apex_leds:
                    if apex_led < total_leds:
                        # Bright white at apex
                        splash_brightness = splash_intensity * (1.0 - icu_splash_progress * 0.5)  # Fade out
                        colors[apex_led] = (
                            int(255 * splash_brightness),
                            int(255 * splash_brightness),
                            int(255 * splash_brightness)
                        )
                        
                        # Expand splash to nearby LEDs
                        for offset in range(1, splash_radius + 1):
                            for target_led in [apex_led - offset, apex_led + offset]:
                                if 0 <= target_led < total_leds:
                                    fade = 1.0 - (offset / splash_radius)
                                    fade = max(0.0, fade)
                                    brightness = splash_intensity * fade * 0.5
                                    r, g, b = colors[target_led]
                                    colors[target_led] = (
                                        min(255, r + int(255 * brightness)),
                                        min(255, g + int(255 * brightness)),
                                        min(255, b + int(255 * brightness))
                                    )
        
        # Phase 3: Flowing gradient (after splash completes)
        if icu_splash_progress >= 1.0:
            # Create flowing gradient that cycles through segments
            gradient_speed = icu_gradient_phase
            
            for seg_idx, (seg_start, seg_length) in enumerate(segments):
                for local_idx in range(seg_length):
                    global_idx = seg_start + local_idx
                    if global_idx >= total_leds:
                        continue
                    
                    # Position along segment (0-1)
                    if seg_idx == 1:
                        # Segment 1 reversed
                        led_pos = (seg_length - 1 - local_idx) / max(1, seg_length - 1)
                    else:
                        led_pos = local_idx / max(1, seg_length - 1)
                    
                    # Create flowing gradient with phase offset
                    gradient_pos = (led_pos + gradient_speed) % 1.0
                    hue = int(gradient_pos * 360) % 360  # Full rainbow cycle
                    saturation = 0.8  # Slightly desaturated for smoother look
                    value = 0.7  # Moderate brightness
                    
                    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, saturation, value)
                    colors[global_idx] = (int(r * 255), int(g * 255), int(b * 255))
        
        return colors

