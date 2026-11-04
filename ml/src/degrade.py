"""Field-camera degradations. Internet photos are sharp and sunny; farm cameras are not.

Every function takes and returns an RGB uint8 numpy array (H, W, 3).
`random_degrade` picks one (sometimes two) at random and is used both for
offline augmentation of training images and online during training.
`degrade_with` applies a named one - used to build the "field-condition" test set.
"""
from __future__ import annotations

import random

import cv2
import numpy as np


def night(img: np.ndarray, rng: random.Random) -> np.ndarray:
    f = img.astype(np.float32) / 255.0
    gamma = rng.uniform(2.0, 3.5)
    f = f ** gamma * rng.uniform(0.5, 0.9)
    f[..., 2] *= 1.1  # slight blue cast, like moonlight
    f += np.random.default_rng(rng.randint(0, 2**31)).normal(0, rng.uniform(0.01, 0.04), f.shape)
    return (np.clip(f, 0, 1) * 255).astype(np.uint8)


def infrared(img: np.ndarray, rng: random.Random) -> np.ndarray:
    """Night-vision look: grayscale, high contrast, vignette (IR LED lights the centre), grain."""
    g = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    g = np.clip((g - 0.5) * rng.uniform(1.1, 1.6) + 0.5, 0, 1)
    h, w = g.shape
    y, x = np.ogrid[:h, :w]
    cy, cx = h / 2 + rng.uniform(-0.1, 0.1) * h, w / 2 + rng.uniform(-0.1, 0.1) * w
    d = np.sqrt(((x - cx) / (w / 2)) ** 2 + ((y - cy) / (h / 2)) ** 2)
    g *= np.clip(1.25 - rng.uniform(0.5, 0.9) * d, 0.15, 1.0)
    g += np.random.default_rng(rng.randint(0, 2**31)).normal(0, rng.uniform(0.02, 0.06), g.shape)
    g = (np.clip(g, 0, 1) * 255).astype(np.uint8)
    return np.stack([g, g, g], -1)


def motion_blur(img: np.ndarray, rng: random.Random) -> np.ndarray:
    k = rng.choice([7, 9, 11, 15, 19])
    kernel = np.zeros((k, k), np.float32)
    kernel[k // 2, :] = 1.0 / k
    M = cv2.getRotationMatrix2D((k / 2 - 0.5, k / 2 - 0.5), rng.uniform(0, 180), 1)
    kernel = cv2.warpAffine(kernel, M, (k, k))
    kernel /= max(kernel.sum(), 1e-6)
    return cv2.filter2D(img, -1, kernel)


def fog(img: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = img.shape[:2]
    noise = np.random.default_rng(rng.randint(0, 2**31)).random((h // 16 + 1, w // 16 + 1)).astype(np.float32)
    noise = cv2.resize(noise, (w, h), interpolation=cv2.INTER_CUBIC)[..., None]
    a = rng.uniform(0.25, 0.65) * (0.6 + 0.8 * noise)
    haze = np.full_like(img, 215, dtype=np.uint8).astype(np.float32)
    return np.clip(img * (1 - a) + haze * a, 0, 255).astype(np.uint8)


def rain(img: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = img.shape[:2]
    layer = np.zeros((h, w), np.uint8)
    r = np.random.default_rng(rng.randint(0, 2**31))
    for _ in range(int(h * w / 350)):
        x, y = int(r.integers(0, w)), int(r.integers(0, h))
        cv2.line(layer, (x, y), (x + 3, y + int(r.integers(8, 20))), 255, 1)
    layer = cv2.GaussianBlur(layer, (3, 3), 0)[..., None].astype(np.float32) / 255
    dark = img.astype(np.float32) * 0.8
    return np.clip(dark * (1 - 0.5 * layer) + 230 * 0.5 * layer, 0, 255).astype(np.uint8)


def low_res(img: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = img.shape[:2]
    s = rng.uniform(0.15, 0.35)
    small = cv2.resize(img, (max(16, int(w * s)), max(16, int(h * s))), interpolation=cv2.INTER_AREA)
    out = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST if rng.random() < 0.3 else cv2.INTER_LINEAR)
    ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, rng.randint(15, 40)])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR) if ok else out  # (jpeg is channel-order agnostic here)


DEGRADATIONS = {
    "night": night, "infrared": infrared, "motion_blur": motion_blur,
    "fog": fog, "rain": rain, "low_res": low_res,
}


def degrade_with(name: str, img: np.ndarray, seed: int = 0) -> np.ndarray:
    return DEGRADATIONS[name](img, random.Random(seed))


def random_degrade(img: np.ndarray, rng: random.Random, p_second: float = 0.2) -> np.ndarray:
    names = list(DEGRADATIONS)
    # night/IR are the most common real condition for a *night watchman*, so weight them up
    weights = [3, 3, 2, 1, 1, 2]
    first = rng.choices(names, weights)[0]
    out = DEGRADATIONS[first](img, rng)
    if rng.random() < p_second:
        second = rng.choice([n for n in ("motion_blur", "low_res", "fog") if n != first])
        out = DEGRADATIONS[second](out, rng)
    return out
