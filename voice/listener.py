"""Voice input listener using Vosk."""
from __future__ import annotations
import json
import queue
import threading
import time
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import pyautogui
from logging_config import get_logger

log = get_logger("mano.voice")


@dataclass
class VoiceConfig:
    """Voice input configuration."""
    enabled: bool = True
    wake_word: str = "input"
    model_path: str = ""
    sample_rate: int = 16000
    block_size: int = 8000
    typing_delay: float = 0.01
    feedback_sound: bool = True


class VoiceInput:
    """Background voice listener with wake word detection."""
    
    def __init__(self, config: VoiceConfig = None):
        self.config = config or VoiceConfig()
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._audio_queue: queue.Queue = queue.Queue()
        self._model = None
        self._recognizer = None
        
        # State
        self._wake_detected = False
        self._text_buffer: list[str] = []
        self._current_partial: str = ""
        self._last_speech_time = 0.0
        self._silence_threshold = 1.5
        
        # Callbacks
        self._on_wake: Optional[Callable[[], None]] = None
        self._on_input: Optional[Callable[[str], None]] = None
        
    def _ensure_model(self) -> bool:
        """Load or download Vosk model."""
        try:
            from vosk import Model, SetLogLevel
            SetLogLevel(-1)
            
            if self.config.model_path and Path(self.config.model_path).exists():
                self._model = Model(self.config.model_path)
                return True

            model_dir = Path.home() / ".cache" / "vosk"
            small_model = model_dir / "vosk-model-small-en-us-0.15"
            
            if not small_model.exists():
                log.info("downloading_vosk_model", size="~50MB")
                self._model = Model(model_name="vosk-model-small-en-us-0.15")
            else:
                self._model = Model(str(small_model))
                
            log.info("voice_model_ready")
            return True
        except Exception as e:
            log.error("voice_model_failed", error=str(e))
            return False
    
    def _audio_callback(self, indata, frames, time_info, status):
        """Stream callback."""
        if status: pass
        self._audio_queue.put(bytes(indata))
    
    def _process_loop(self):
        """Main processing loop."""
        import sounddevice as sd
        from vosk import KaldiRecognizer
        
        self._recognizer = KaldiRecognizer(self._model, self.config.sample_rate)
        self._recognizer.SetWords(True)
        
        with sd.RawInputStream(
            samplerate=self.config.sample_rate,
            blocksize=self.config.block_size,
            dtype='int16',
            channels=1,
            callback=self._audio_callback
        ):
            while self._running:
                # Check timeouts consistently every iteration
                self._check_timeouts()
                
                try:
                    data = self._audio_queue.get(timeout=0.1)
                except queue.Empty:
                    continue
                
                if self._recognizer.AcceptWaveform(data):
                    result = json.loads(self._recognizer.Result())
                    self._handle_result(result.get('text', ''))
                else:
                    partial = json.loads(self._recognizer.PartialResult())
                    self._handle_partial(partial.get('partial', ''))

    def _handle_partial(self, text: str):
        """Process partial recognition results."""
        if not text: return
        
        text_lower = text.lower()
        wake = self.config.wake_word.lower()
        
        if not self._wake_detected:
            if wake in text_lower:
                self._trigger_wake()
        else:
            # We are listening. If text changed, update activity time.
            if text != self._current_partial:
                self._last_speech_time = time.time()
                self._current_partial = text

    def _handle_result(self, text: str):
        """Process final recognition results."""
        if not text: return
        
        text_lower = text.lower()
        wake = self.config.wake_word.lower()
        
        if not self._wake_detected:
            if wake in text_lower:
                self._trigger_wake()
                # If there's text after wake word, buffer it
                if len(text_lower) > len(wake):
                    self._buffer_text(text, wake)
        else:
            self._buffer_text(text, wake)

    def _trigger_wake(self):
        """Activate listening state."""
        self._wake_detected = True
        self._last_speech_time = time.time()
        self._text_buffer.clear()
        self._current_partial = ""
        
        if self._on_wake: self._on_wake()
        if self.config.feedback_sound: self._play_beep()
        log.debug("voice_input_active")

    def _buffer_text(self, text: str, wake_word: str):
        """Clean and buffer text."""
        # Strip wake word if present at start (case-insensitive)
        if text.lower().startswith(wake_word):
            text = text[len(wake_word):].strip()
            
        if text:
            self._text_buffer.append(text)
            self._last_speech_time = time.time()
            self._current_partial = ""

    def _check_timeouts(self):
        """Check for silence timeout and commit/reset."""
        if not self._wake_detected: return
        
        if time.time() - self._last_speech_time > self._silence_threshold:
            self._commit_and_reset()

    def _commit_and_reset(self):
        """Type buffered text and reset state."""
        # Combine buffer and any hanging partial
        full_text = ' '.join(self._text_buffer)
        
        # Handle current partial if it exists (and isn't just the wake word)
        if self._current_partial:
            partial = self._current_partial
            wake = self.config.wake_word.lower()
            if partial.lower().startswith(wake):
                partial = partial[len(wake):].strip()
            if partial:
                full_text += (' ' if full_text else '') + partial

        full_text = full_text.strip()
        
        if full_text:
            log.info("typing", text=full_text)
            if self._on_input: self._on_input(full_text)
            pyautogui.write(full_text, interval=self.config.typing_delay)
        
        self._reset_state()

    def _reset_state(self):
        """Reset listener state."""
        self._wake_detected = False
        self._text_buffer.clear()
        self._current_partial = ""
        self._last_speech_time = 0.0
        if self._recognizer:
            self._recognizer.Reset()

    def _play_beep(self):
        """Play feedback sound."""
        try:
            subprocess.run(['afplay', '/System/Library/Sounds/Pop.aiff'], 
                         capture_output=True, timeout=0.1)
        except Exception: pass

    def start(self) -> bool:
        """Start background listener."""
        if self._running: return True
        if not self.config.enabled or not self._ensure_model(): return False
        
        self._running = True
        self._thread = threading.Thread(target=self._process_loop, daemon=True)
        self._thread.start()
        return True
    
    def stop(self):
        """Stop listener."""
        self._running = False
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None
        self._commit_and_reset()
    
    def on_wake(self, callback: Callable[[], None]):
        self._on_wake = callback
    
    def on_input(self, callback: Callable[[str], None]):
        self._on_input = callback
