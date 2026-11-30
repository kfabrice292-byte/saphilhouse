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

def load_audio(path, max_dur=None):
    tmp = "assets/temp_read.wav"
    cmd = [FFMPEG, '-y', '-i', path]
    if max_dur:
        cmd += ['-t', str(max_dur)]
    cmd += ['-ar', str(SAMPLE_RATE), '-ac', '1', tmp]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with wave.open(tmp, 'rb') as wf:
        raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    try:
        os.remove(tmp)
    except:
        pass
    return raw

# Master audio arrays
voice_audio = np.zeros(TOTAL_SAMPLES, dtype=np.float32)
sfx_audio = np.zeros(TOTAL_SAMPLES, dtype=np.float32)

CUES = [
    ("c0", 0.6),   # Saphil House : résidences de standing. (ends ~3.2s)
    ("c1", 4.4),   # Bien plus qu'une résidence... (ends ~6.6s)
    ("c2", 6.9),   # ...le début d'un séjour d'exception. (ends ~9.3s)
    ("c3", 9.6),   # Une autonomie totale : énergie, eau et climatisation. (ends ~13.4s)
    ("c4", 13.8),  # Une conciergerie dédiée... (ends ~16.0s)
    ("c5", 16.3),  # ...et votre navette aéroport. (ends ~18.8s)
    ("c6", 19.8),  # Facturation officielle pour vos missions. (Stamp hits 21.4s)
    ("c7", 24.0),  # L'équilibre parfait entre élégance et intimité. (ends ~26.8s)
    ("c8", 28.2)   # Saphil House : l'expérience en plus. (ends ~31.2s)
]

print("Assembling voiceover with exact visual synchronization...", flush=True)
for tag, t_start in CUES:
    p = f"assets/audio_final/{tag}.mp3"
    arr = load_audio(p)
    s = int(t_start * SAMPLE_RATE)
    e = min(TOTAL_SAMPLES, s + len(arr))
    voice_audio[s:e] += arr[:e - s] * 1.35
    print(f"  {tag} placed at {t_start:.1f}s -> ends at {t_start + len(arr)/SAMPLE_RATE:.1f}s", flush=True)

# Sound effects (Soft, pleasant, subtle)
def add_soft_bell(t_sec, vol=0.14):
    dur = 1.0
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 4.0)
    sig = (np.sin(2*math.pi*587.33*t) + np.sin(2*math.pi*880*t) + np.sin(2*math.pi*1174.66*t)) / 3.0 * env * vol
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

def add_gentle_whoosh(t_sec, vol=0.10):
    dur = 0.55
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.sin(np.pi * (t / dur)) ** 2
    noise = np.random.uniform(-1, 1, n).astype(np.float32)
    kernel_size = 50
    noise = np.convolve(noise, np.ones(kernel_size)/kernel_size, mode='same')
    sig = noise * env * vol
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

def add_chat_bubble(t_sec, vol=0.12):
    dur = 0.15
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 32.0)
    sig = np.sin(2*math.pi*(500 + 800*t)*t) * env * vol
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

def add_stamp_thud(t_sec, vol=0.20):
    dur = 0.30
    n = int(dur * SAMPLE_RATE)
    t = np.linspace(0, dur, n, endpoint=False)
    env = np.exp(-t * 22.0)
    sig = np.sin(2*math.pi*75*np.exp(-t*10)*t) * env * vol
    idx = int(t_sec * SAMPLE_RATE)
    end = min(TOTAL_SAMPLES, idx + n)
    sfx_audio[idx:end] += sig[:end - idx]

print("Adding gentle luxury sound design...", flush=True)
add_soft_bell(0.4, vol=0.15)
add_gentle_whoosh(3.8, vol=0.11)
add_gentle_whoosh(8.9, vol=0.09)
add_chat_bubble(14.7, vol=0.10)
add_chat_bubble(15.7, vol=0.10)
add_chat_bubble(16.8, vol=0.10)
add_chat_bubble(18.0, vol=0.08)
add_stamp_thud(21.4, vol=0.18) # Stamp dropped on invoice
add_gentle_whoosh(27.9, vol=0.12)
add_soft_bell(28.2, vol=0.16)

# Background music (read only first 34s)
print("Loading background acoustic music track...", flush=True)
bg_arr = load_audio("assets/bg_music.mp3", max_dur=34.0)
if len(bg_arr) < TOTAL_SAMPLES:
    bg_arr = np.tile(bg_arr, int(math.ceil(TOTAL_SAMPLES / len(bg_arr))))
music = bg_arr[:TOTAL_SAMPLES].copy()

# Fades
in_len = int(1.2 * SAMPLE_RATE)
out_len = int(2.5 * SAMPLE_RATE)
music[:in_len] *= np.linspace(0, 1, in_len)
music[-out_len:] *= np.linspace(1, 0, out_len)

# Dynamic ducking (instantaneous O(N) moving average)
k = int(0.35 * SAMPLE_RATE)
cs = np.cumsum(np.abs(voice_audio))
voice_env = np.zeros_like(voice_audio)
voice_env[k:] = (cs[k:] - cs[:-k]) / k
duck = 1.0 - 0.40 * np.clip(voice_env * 2.8, 0, 1)
music = music * 0.15 * duck

# Master stereo mix
mix_left = np.clip(voice_audio + sfx_audio + music, -0.98, 0.98)
mix_right = np.clip(voice_audio + sfx_audio + music, -0.98, 0.98)

pcm = np.empty((TOTAL_SAMPLES, 2), dtype=np.int16)
pcm[:, 0] = (mix_left * 32767).astype(np.int16)
pcm[:, 1] = (mix_right * 32767).astype(np.int16)

soundtrack_path = "assets/master_final.wav"
with wave.open(soundtrack_path, 'wb') as wf:
    wf.setnchannels(2)
    wf.setsampwidth(2)
    wf.setframerate(SAMPLE_RATE)
    wf.writeframes(pcm.tobytes())

print(f"Soundtrack mixed successfully! Size: {os.path.getsize(soundtrack_path)/1024/1024:.2f} MB", flush=True)

# Mux into video
print("Muxing final video with master soundtrack...", flush=True)
temp_vid = "assets/temp_motion_video.mp4"
final_vid = "assets/presentation.mp4"

if os.path.exists(final_vid):
    remux_cmd = [
        FFMPEG, '-y',
        '-i', final_vid,
        '-i', soundtrack_path,
        '-c:v', 'copy',
        '-c:a', 'aac',
        '-b:a', '192k',
        '-map', '0:v:0',
        '-map', '1:a:0',
        '-shortest',
        temp_vid
    ]
    subprocess.run(remux_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    os.replace(temp_vid, final_vid)
    print(f"SUCCESS: presentation.mp4 updated with master soundtrack! Size: {os.path.getsize(final_vid)/1024/1024:.2f} MB", flush=True)
else:
    print("presentation.mp4 not found.", flush=True)
