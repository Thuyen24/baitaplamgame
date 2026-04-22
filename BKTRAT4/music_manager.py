"""
Background Music Generator - Synthesized dramatic music for Z-Hand Survival
- Intro music: epic theme
- Map 1: daytime peaceful but tense
- Map 2: intense danger
- Map 3: dark nightmare boss music
"""

import numpy as np
import pygame
from typing import Optional


def _add_reverb_echo(audio: np.ndarray, sr: int, delay_ms: float = 150, decay: float = 0.5) -> np.ndarray:
    """
    Add echo/reverb effect to make sound more ominous
    delay_ms: echo delay in milliseconds
    decay: volume decay per echo (0.5 = 50% louder second echo)
    """
    delay_samples = int(sr * delay_ms / 1000.0)
    result = np.copy(audio)
    
    # Add 2-3 echoes for reverb effect
    for echo_num in range(1, 3):
        echo_delay = delay_samples * echo_num
        echo_decay = decay ** echo_num
        
        if echo_delay < len(audio):
            echo_part = audio[:-echo_delay] * echo_decay if echo_delay > 0 else audio * echo_decay
            result[echo_delay:echo_delay+len(echo_part)] += echo_part
    
    # Normalize to prevent clipping
    max_val = np.max(np.abs(result))
    if max_val > 1.0:
        result = result / max_val
    
    return result


def _synth_music(
    base_freq: float,
    bpm: float,
    duration_s: float,
    note_sequence: list,  # [(freq_mult, beat_duration), ...]
    volume: float = 0.25,
    add_reverb: bool = True,
) -> Optional[pygame.mixer.Sound]:
    """
    Synthesize background music with note sequence.
    note_sequence: list of (frequency_multiplier, duration_in_beats)
    Example: [(1.0, 1), (1.25, 1), (1.5, 2)] = C, E, G (quarter, quarter, half note)
    """
    try:
        sr = 22050
        total_samples = int(sr * duration_s)
        music = np.zeros(total_samples, dtype=np.float64)
        
        beat_duration_s = 60.0 / bpm
        pos = 0
        
        for freq_mult, beat_dur in note_sequence:
            freq = base_freq * freq_mult
            samples = int(sr * beat_duration_s * beat_dur)
            if pos + samples > total_samples:
                samples = total_samples - pos
            if samples <= 0:
                break
                
            t = np.arange(samples, dtype=np.float64) / sr
            # Envelope: fade in + fade out
            env = np.ones(samples, dtype=np.float64)
            fade_in = min(int(sr * 0.05), samples // 4)
            fade_out = min(int(sr * 0.1), samples // 4)
            if fade_in > 0:
                env[:fade_in] = np.linspace(0, 1, fade_in)
            if fade_out > 0:
                env[-fade_out:] = np.linspace(1, 0, fade_out)
            
            # Generate tone (sine wave)
            tone = np.sin(2 * np.pi * freq * t) * env
            music[pos:pos+samples] = tone
            pos += samples
        
        # Normalize & apply volume
        max_val = np.max(np.abs(music))
        if max_val > 0:
            music = music / max_val * volume
        
        # Add reverb/echo for ominous effect
        if add_reverb:
            music = _add_reverb_echo(music, sr, delay_ms=180, decay=0.4)
        
        audio = (music * 32767).astype(np.int16)
        stereo = np.column_stack((audio, audio))
        return pygame.mixer.Sound(stereo)
    except Exception as e:
        print(f"Error synthesizing music: {e}")
        return None


def create_intro_music() -> Optional[pygame.mixer.Sound]:
    """Zombie apocalypse intro - dramatic survival horn theme"""
    # F minor - apocalypse alert
    notes = [
        # Alarm/horn: rising warning
        (1.0, 0.5), (1.5, 0.5), (2.0, 1.0),
        # Apocalypse bell: low, resonant + dissonance
        (0.5, 1.0), (0.55, 1.0),  # Minor 2nd dissonance (ominous)
        # Tension build
        (1.0, 0.5), (1.5, 0.5), (2.0, 1.0),
    ]
    return _synth_music(base_freq=87.3, bpm=70, duration_s=8, note_sequence=notes, volume=0.30, add_reverb=True)


def create_map1_music() -> Optional[pygame.mixer.Sound]:
    """Map 1: Daylight survival - tense zombie apocalypse theme"""
    # Minor key progression (survival horror)
    # A minor: A-E-C-E pattern (apocalypse theme)
    notes = [
        # Main theme: haunting but manageable
        (1.0, 0.75), (1.67, 0.5), (0.75, 0.5), (1.67, 0.75),
        (1.0, 0.75), (1.67, 0.5), (0.75, 0.5), (1.67, 0.75),
        # Bridge: rising tension
        (1.25, 0.5), (1.5, 0.5), (1.75, 1.0),
    ]
    # Repeat with variation + add dissonance
    notes = notes + notes + notes
    # Add some dissonant notes for horror effect
    for i in range(len(notes)):
        if i % 4 == 3:  # Every 4th note
            orig_mult = notes[i][0]
            notes.insert(i+1, (orig_mult * 1.05, notes[i][1] * 0.3))  # Minor 2nd dissonance
    return _synth_music(base_freq=110.0, bpm=85, duration_s=12, note_sequence=notes, volume=0.28, add_reverb=True)


def create_map2_music() -> Optional[pygame.mixer.Sound]:
    """Map 2: Sunset danger - intense zombie chase theme"""
    # E minor - dark intensity (zombie theme)
    # E-G-B pattern with dissonance
    notes = [
        # Driving rhythm: survival pulse
        (1.0, 0.33), (1.5, 0.33), (2.0, 0.33),  # E G B
        (1.0, 0.33), (1.5, 0.33), (2.0, 0.33),  # repeat
        # Tension builder
        (0.75, 0.25), (1.0, 0.25), (1.25, 0.5),
        # Build to climax
        (2.0, 0.5), (2.5, 0.5),
    ]
    # Repeat with escalation
    notes = notes + notes + notes
    return _synth_music(base_freq=82.4, bpm=110, duration_s=12, note_sequence=notes, volume=0.29, add_reverb=True)


def create_map3_music() -> Optional[pygame.mixer.Sound]:
    """Map 3: Nightmare - dark horror boss battle music"""
    # C# minor - ultra dark, boss confrontation
    # Dissonant, low frequency horror theme
    notes = [
        # Ominous low power chords
        (1.0, 0.5), (1.5, 0.25), (1.0, 0.25),
        (0.75, 0.5), (1.25, 0.25), (0.75, 0.25),
        # Horror build-up
        (0.5, 0.5), (1.0, 0.25), (1.5, 0.5),
        # Boss presence
        (2.0, 0.75), (1.0, 0.5),
    ]
    # Repeat with rising intensity
    notes = notes + notes + notes
    return _synth_music(base_freq=69.3, bpm=95, duration_s=12, note_sequence=notes, volume=0.31, add_reverb=True)


class MusicManager:
    """Handle background music playback with fade in/out"""
    
    def __init__(self):
        self.current_music: Optional[pygame.mixer.Sound] = None
        self.current_channel: Optional[pygame.mixer.Channel] = None
        self.is_playing = False
        self.use_streaming = False
        
    def load_music(self, music: Optional[pygame.mixer.Sound]) -> None:
        """Load a generated music sound object"""
        self.current_music = music
        self.use_streaming = False
        
    def load_music_file(self, filepath: str) -> None:
        """Load streaming music from file (mp3, wav, etc)"""
        try:
            pygame.mixer.music.load(filepath)
            self.use_streaming = True
        except Exception as e:
            print(f"Error loading music file {filepath}: {e}")
            self.use_streaming = False
        
    def play(self, fade_in_ms: int = 1000) -> None:
        """Play current music with fade in"""
        if self.use_streaming:
            try:
                # Stop current channel if any
                if self.current_channel:
                    self.current_channel.stop()
                pygame.mixer.music.play(-1, fade_ms=fade_in_ms)
                self.is_playing = True
            except Exception as e:
                print(f"Error playing streaming music: {e}")
            return
            
        if not self.current_music:
            return
        try:
            pygame.mixer.music.stop() # stop streaming if any
            if self.current_channel:
                self.current_channel.stop()
            self.current_channel = self.current_music.play(-1, fade_ms=fade_in_ms)  # Loop
            self.is_playing = True
        except Exception as e:
            print(f"Error playing music: {e}")
    
    def stop(self, fade_out_ms: int = 500) -> None:
        """Stop music with fade out"""
        if self.use_streaming:
            try:
                pygame.mixer.music.fadeout(fade_out_ms)
            except Exception:
                pygame.mixer.music.stop()
            self.is_playing = False
            return
            
        if self.current_channel:
            try:
                self.current_channel.fadeout(fade_out_ms)
            except Exception:
                self.current_channel.stop()
            self.is_playing = False
    
    def set_volume(self, volume: float) -> None:
        """Set music volume (0.0 - 1.0)"""
        if self.use_streaming:
            pygame.mixer.music.set_volume(volume)
        if self.current_channel:
            self.current_channel.set_volume(volume)


# Global music manager
_music_manager: Optional[MusicManager] = None


def init_music() -> MusicManager:
    """Initialize music system"""
    global _music_manager
    _music_manager = MusicManager()
    try:
        pygame.mixer.init(22050, -16, 2, 512)
    except pygame.error as e:
        print(f"Warning: Mixer init failed: {e}")
    return _music_manager


def get_music_manager() -> Optional[MusicManager]:
    """Get global music manager"""
    return _music_manager


import os

def check_custom_music_file(filename_prefix: str) -> Optional[str]:
    """Helper to check if a custom music file exists in assets/music"""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    music_dir = os.path.join(base_dir, "assets", "music")
    if not os.path.isdir(music_dir):
        return None
    for ext in [".mp3", ".wav", ".ogg"]:
        filepath = os.path.join(music_dir, f"{filename_prefix}{ext}")
        if os.path.isfile(filepath):
            return filepath
    return None

def play_intro_music() -> None:
    """Play intro / hub music"""
    mgr = get_music_manager()
    if not mgr:
        return
    
    # Ưu tiên tìm nhacnengame.mp3 hoặc intro.mp3
    loaded_file = check_custom_music_file("nhacnengame") or check_custom_music_file("intro")
    
    if loaded_file:
        mgr.load_music_file(loaded_file)
    else:
        music = create_intro_music()
        mgr.load_music(music)
    
    mgr.play(fade_in_ms=1000)

def play_music_for_map(map_id: int) -> None:
    """Play appropriate music for map"""
    mgr = get_music_manager()
    if not mgr:
        return
    
    # Lấy file nhạc nền theo tên nhacman1, nhacman2... hoặc map1, map2...
    loaded_file = check_custom_music_file(f"nhacman{map_id}") or check_custom_music_file(f"map{map_id}")

    if loaded_file:
        mgr.load_music_file(loaded_file)
    else:
        if map_id == 1:
            music = create_map1_music()
            mgr.load_music(music)
        elif map_id == 2:
            music = create_map2_music()
            mgr.load_music(music)
        else:  # map 3+
            music = create_map3_music()
            mgr.load_music(music)
    
    mgr.play(fade_in_ms=1500)
