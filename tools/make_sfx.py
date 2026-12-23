"""
Synthesizes the custom sound effects for the daily Reel into reels/public/sfx/:

  pop.wav      captions and the penne appearing
  tink.wav     dry penne hitting a glazed ceramic plate (tink-2 and tink-3: other pitches)
  tink-soft.wav  the smaller second contact as it tips over
  roll.wav     the ridges rattling as it rolls on the plate

The whoosh, click and ding come from Remotion's own library (@remotion/sfx).
Run:  python3 tools/make_sfx.py
"""

import wave
from pathlib import Path

import numpy as np

RATE = 48_000
OUT = Path(__file__).resolve().parent.parent / "reels" / "public" / "sfx"
rng = np.random.default_rng(7)  # fixed seed: the same sounds every run


def t_axis(seconds: float) -> np.ndarray:
    return np.arange(int(RATE * seconds)) / RATE


def high_pass(x: np.ndarray, cutoff: float) -> np.ndarray:
    """One-pole high-pass filter."""
    rc = 1 / (2 * np.pi * cutoff)
    a = rc / (rc + 1 / RATE)
    y = np.zeros_like(x)
    for n in range(1, len(x)):
        y[n] = a * (y[n - 1] + x[n] - x[n - 1])
    return y


def save(name: str, x: np.ndarray, peak: float = 0.9) -> None:
    x = x / (np.max(np.abs(x)) + 1e-9) * peak
    fade = min(len(x), int(RATE * 0.004))
    x[-fade:] *= np.linspace(1, 0, fade)  # no click at the end
    OUT.mkdir(parents=True, exist_ok=True)
    with wave.open(str(OUT / name), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((x * 32767).astype(np.int16).tobytes())


def pop() -> np.ndarray:
    t = t_axis(0.18)
    freq = 280 + 540 * np.minimum(t / 0.035, 1)          # quick upward sweep
    phase = 2 * np.pi * np.cumsum(freq) / RATE
    env = np.minimum(t / 0.002, 1) * np.exp(-t / 0.045)
    body = np.sin(phase) + 0.25 * np.sin(2 * phase)
    click = np.zeros_like(t)
    click[: int(RATE * 0.001)] = rng.normal(0, 1, int(RATE * 0.001))
    return body * env + 0.3 * high_pass(click, 2000)


def ceramic_hit(scale: float, length: float, brightness: float) -> np.ndarray:
    """Short noise transient plus the inharmonic ring of a glazed plate."""
    t = t_axis(length)
    partials = [(1850, 0.55, 0.090), (2900, 1.0, 0.060), (4300, 0.7, 0.045),
                (6100, 0.45 * brightness, 0.030), (8200, 0.25 * brightness, 0.020)]
    ring = sum(a * np.sin(2 * np.pi * f * scale * t + rng.uniform(0, 6.28)) * np.exp(-t / tau)
               for f, a, tau in partials)
    burst = np.zeros_like(t)
    n = int(RATE * 0.004)
    burst[:n] = rng.normal(0, 1, n) * np.linspace(1, 0, n)
    thump = np.sin(2 * np.pi * 700 * t) * np.exp(-t / 0.012)  # the hollow pasta itself
    return ring + 0.8 * high_pass(burst, 1500) + 0.35 * thump


def roll() -> np.ndarray:
    """Tiny ridge clicks, slowing and fading as the penne rolls to a stop."""
    t = t_axis(1.7)
    x = np.zeros_like(t)
    pos, rate = 0.0, 30.0
    while pos < 1.55:
        start = int(pos * RATE)
        n = int(RATE * 0.006)
        if start + n >= len(x):
            break
        tt = np.arange(n) / RATE
        f = rng.uniform(3200, 5200)
        click = np.sin(2 * np.pi * f * tt) * np.exp(-tt / 0.0018)
        x[start:start + n] += click * (1 - pos / 1.6) ** 1.5 * rng.uniform(0.5, 1.0)
        rate = max(9.0, rate * 0.985)
        pos += rng.uniform(0.7, 1.3) / rate
    rumble = high_pass(np.cumsum(rng.normal(0, 1, len(t))), 80)
    rumble = rumble / (np.max(np.abs(rumble)) + 1e-9) * np.exp(-t / 0.6)
    return x + 0.12 * rumble


if __name__ == "__main__":
    save("pop.wav", pop())
    save("tink.wav", ceramic_hit(1.0, 0.35, 1.0))
    save("tink-2.wav", ceramic_hit(1.07, 0.33, 0.9))
    save("tink-3.wav", ceramic_hit(0.94, 0.36, 1.0))
    save("tink-soft.wav", ceramic_hit(0.93, 0.25, 0.6), peak=0.5)
    save("roll.wav", roll(), peak=0.6)
    print(f"Sound effects written to {OUT}")
