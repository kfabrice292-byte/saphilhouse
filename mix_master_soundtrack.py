import os
import math
import numpy as np
import subprocess
import imageio_ffmpeg
import wave

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
SAMPLE_RATE = 44100
DUR = 33.4
TOTAL_SAMPLES = int(DUR * SAMPLE_RATE)

# Create empty master audio channels
master_audio = np.zeros(TOTAL_SAMPLES, dtype=np.float32)
sfx_audio = np.zeros(TOTAL_SAMPLES, dtype=np.float32)

# Helper: load mp3 to mono float32 array at 44100Hz
def load_audio_as_array(path):
    cmd = [
        FFMPEG, '-y', '-i', path,
        '-f', 's16le', '-acodec', 'pcm_s16le',
        '-ar', str(SAMPLE_RATE), '-ac', '1', '-'
    ]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    raw = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    return raw

# 1. Place Voice Parts
TIMESTAMPS = [
    0.6,   # Part 0: Saphil House...
    4.4,   # Part 1: Bien plus qu'une simple résidence...
    6.6,   # Part 2: ...le début d'un séjour d'exception, à quinze minutes de l'aéroport.
    9.1,   # Part 3: Une autonomie absolue 24h/24 : électricité continue, réserve d'eau...
    14.0,  # Part 4: Profitez d'une conciergerie dédiée à vos besoins...
    16.5,  # Part 5: ...et d'une navette aéroport personnalisée dès votre arrivée.
    19.8,  # Part 6: Pour vos entreprises, une facturation officielle conforme aux normes.
    24.2,  # Part 7: Le parfait équilibre entre élégance, intimité et sérénité.
    28.0   # Part 8: Saphil House : le confort de chez soi, l'expérience en plus.
]

print("Loading voiceover parts...")
for i, t_start in enumerate(TIMESTAMPS):
    p_path = f"assets/audio_parts/part_{i:02d}.mp3"
    arr = load_audio_as_array(p_path)
    s_idx = int(t_start * SAMPLE_RATE)
    e_idx = min(TOTAL_SAMPLES, s_idx + len(arr))
    actual_len = e_idx - s_idx
    master_audio[s_idx:e_idx] += arr[:actual_len] * 1.35
    print(f"Placed part {i} at {t_start}s (duration {len(arr)/SAMPLE_RATE:.2f}s)")

# 2. Synthesize Soft Sound Effects
def add_soft_chime(t_sec, freqs=[523.25, 659.25, 783.99, 1046.50], dur=1.2, vol=0.15):
    # Gentle Rhodes / bell chord
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 3.5)
    sig = np.zeros(n, dtype=np.float32)
    for f in freqs:
        sig += np.sin(2 * math.pi * f * t) * env
    sig = (sig / len(freqs)) * vol
    
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

def add_soft_whoosh(t_sec, dur=0.6, vol=0.12):
    # Smooth warm filtered whoosh
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.sin(np.pi * (t / dur)) ** 2
    # Sine wave frequency sweep + soft low-pass noise
    noise = np.random.uniform(-1, 1, n).astype(np.float32)
    # Simple moving average to smooth noise
    kernel_size = 45
    noise = np.convolve(noise, np.ones(kernel_size)/kernel_size, mode='same')
    sweep = np.sin(2 * math.pi * (180 + 220 * np.sin(np.pi * t / dur)) * t)
    sig = (noise * 0.6 + sweep * 0.4) * env * vol
    
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

def add_soft_stamp(t_sec, vol=0.25):
    # Satisfying deep soft stamp thud
    dur = 0.35
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 18.0)
    sig = np.sin(2 * math.pi * 75 * np.exp(-t * 12) * t) * env * vol
    
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

def add_chat_pop(t_sec, vol=0.14):
    # Gentle bubble pop / water droplet
    dur = 0.20
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 28.0)
    sig = np.sin(2 * math.pi * (450 + 750 * t) * t) * env * vol
    
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

print("Adding subtle soft sound effects...")
add_soft_chime(0.4, vol=0.18)      # Intro reveal
add_soft_whoosh(3.8, vol=0.14)     # Transition to cream
add_soft_whoosh(8.9, vol=0.12)     # Autonomie cards
add_chat_pop(14.7, vol=0.12)       # Message 1
add_chat_pop(15.7, vol=0.12)       # Message 2
add_chat_pop(16.8, vol=0.12)       # Message 3
add_chat_pop(18.0, vol=0.10)       # Message 4
add_soft_stamp(21.4, vol=0.22)     # Facture Stamp impact
add_soft_whoosh(27.9, vol=0.15)    # Transition to dark outro
add_soft_chime(28.2, vol=0.20)     # Final outro chord

# 3. Load & Process Background Music
print("Loading background music...")
music_arr = load_audio_as_array("assets/bg_music.mp3")
# Loop or slice music to TOTAL_SAMPLES
if len(music_arr) < TOTAL_SAMPLES:
    reps = int(math.ceil(TOTAL_SAMPLES / len(music_arr)))
    music_arr = np.tile(music_arr, reps)
music_track = music_arr[:TOTAL_SAMPLES].copy()

# Apply music fade-in (1.5s) and fade-out (3.0s)
fade_in_len = int(1.5 * SAMPLE_RATE)
fade_out_len = int(2.5 * SAMPLE_RATE)
music_track[:fade_in_len] *= np.linspace(0, 1, fade_in_len)
music_track[-fade_out_len:] *= np.linspace(1, 0, fade_out_len)

# Music volume calibrated to soft background level (0.16)
# With dynamic ducking when voice speaks:
voice_presence = np.abs(master_audio)
# Smooth envelope of voice presence
kernel = int(0.3 * SAMPLE_RATE)
envelope = np.convolve(voice_presence, np.ones(kernel)/kernel, mode='same')
duck_factor = 1.0 - 0.45 * np.clip(envelope * 3.0, 0, 1)
music_track = music_track * 0.16 * duck_factor

# 4. Final Mix (Stereo)
final_left = master_audio + sfx_audio + music_track
final_right = master_audio + sfx_audio + music_track

# Clip to avoid any digital distortion
final_left = np.clip(final_left, -0.98, 0.98)
final_right = np.clip(final_right, -0.98, 0.98)

# Convert to 16-bit PCM stereo
stereo_pcm = np.empty((TOTAL_SAMPLES, 2), dtype=np.int16)
stereo_pcm[:, 0] = (final_left * 32767).astype(np.int16)
stereo_pcm[:, 1] = (final_right * 32767).astype(np.int16)

out_wav = "assets/master_soundtrack.wav"
with wave.open(out_wav, 'wb') as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SAMPLE_RATE)
    wf.writeframes(stereo_pcm.tobytes())

print(f"Master soundtrack generated! Size: {os.path.getsize(out_wav)/1024/1024:.2f} MB, Duration: {TOTAL_SAMPLES/SAMPLE_RATE:.2f}s")
