from __future__ import annotations

import random

import numpy as np
import pandas as pd
import torch
from PIL import Image
from torch.utils.data import Dataset
from torchvision import transforms as T

from . import config as C
from .degrade import random_degrade

MEAN, STD = [0.485, 0.456, 0.406], [0.229, 0.224, 0.225]
CLASS_TO_IDX = {c: i for i, c in enumerate(C.CLASSES)}


class RandomFieldDegrade:
    """Online degradation: the model sees a fresh night/IR/blur/fog/rain/low-res variant each epoch."""

    def __init__(self, p: float):
        self.p = p

    def __call__(self, img: Image.Image) -> Image.Image:
        if random.random() > self.p:
            return img
        return Image.fromarray(random_degrade(np.asarray(img), random.Random()))


def train_tf(size: int = C.IMG_SIZE, p_degrade: float = 0.3):
    """CPU side only: cheap geometric ops, returns a uint8 tensor. Colour jitter + normalisation
    happen on the GPU in `gpu_train_prep` (hue-jitter on CPU was the training bottleneck)."""
    return T.Compose([
        RandomFieldDegrade(p_degrade),
        T.RandomResizedCrop(size, scale=(0.55, 1.0), ratio=(0.75, 1.33)),
        T.RandomHorizontalFlip(),
        T.PILToTensor(),
    ])


_MEAN_T = torch.tensor(MEAN).view(1, 3, 1, 1)
_STD_T = torch.tensor(STD).view(1, 3, 1, 1)


def gpu_train_prep(x_uint8: torch.Tensor) -> torch.Tensor:
    """uint8 batch on GPU -> random brightness/contrast/saturation jitter -> normalised float."""
    x = x_uint8.float() / 255.0
    n = x.shape[0]
    b = 1 + (torch.rand(n, 1, 1, 1, device=x.device) - 0.5) * 0.6
    c = 1 + (torch.rand(n, 1, 1, 1, device=x.device) - 0.5) * 0.6
    s = 1 + (torch.rand(n, 1, 1, 1, device=x.device) - 0.5) * 0.6
    x = x * b
    m = x.mean(dim=(1, 2, 3), keepdim=True)
    x = (x - m) * c + m
    g = x.mean(1, keepdim=True)
    x = ((x - g) * s + g).clamp(0, 1)
    return (x - _MEAN_T.to(x.device)) / _STD_T.to(x.device)


def worker_init(_):
    """Avoid every loader worker spawning a full set of OpenCV/torch threads."""
    import cv2
    cv2.setNumThreads(1)
    torch.set_num_threads(1)


def eval_tf(size: int = C.IMG_SIZE):
    return T.Compose([T.Resize((size, size)), T.ToTensor(), T.Normalize(MEAN, STD)])


class WildlifeDataset(Dataset):
    def __init__(self, split: str, transform):
        df = pd.read_csv(C.PROCESSED_DIR / "manifest.csv")
        self.df = df[df.split == split].reset_index(drop=True)
        self.transform = transform

    def __len__(self):
        return len(self.df)

    def __getitem__(self, i):
        r = self.df.iloc[i]
        img = Image.open(C.PROCESSED_DIR / r.file).convert("RGB")
        return self.transform(img), CLASS_TO_IDX[r.cls]

    @property
    def targets(self):
        return [CLASS_TO_IDX[c] for c in self.df.cls]


def class_balanced_weights(targets: list[int]) -> torch.Tensor:
    counts = np.bincount(targets, minlength=len(C.CLASSES)).astype(float)
    return torch.tensor([1.0 / counts[t] for t in targets], dtype=torch.double)


class ThreadLoader:
    """Drop-in replacement for DataLoader that uses threads, not processes.

    On this Windows machine every extra process re-loads the torch DLLs and exhausts the paging file
    (WinError 1455). PIL/OpenCV release the GIL, so threads give most of the speed-up at no memory cost.
    `indices` may be a list (one epoch) or None (sequential over the whole dataset).
    """

    def __init__(self, dataset, batch_size=64, indices=None, shuffle=False, threads=8, drop_last=False, prefetch=3):
        self.ds, self.bs, self.indices = dataset, batch_size, indices
        self.shuffle, self.threads, self.drop_last, self.prefetch = shuffle, threads, drop_last, prefetch

    def __len__(self):
        n = len(self.indices) if self.indices is not None else len(self.ds)
        return n // self.bs if self.drop_last else -(-n // self.bs)

    def __iter__(self):
        from concurrent.futures import ThreadPoolExecutor
        idx = list(self.indices) if self.indices is not None else list(range(len(self.ds)))
        if self.shuffle:
            random.shuffle(idx)
        batches = [idx[i:i + self.bs] for i in range(0, len(idx), self.bs)]
        if self.drop_last and batches and len(batches[-1]) < self.bs:
            batches.pop()
        with ThreadPoolExecutor(self.threads) as ex:
            def load(b):
                items = [self.ds[i] for i in b]
                return torch.stack([x for x, _ in items]), torch.tensor([y for _, y in items])
            # one pool of batch-level jobs; each job loads its own images sequentially
            futures = []
            it = iter(batches)
            for b in it:
                futures.append(ex.submit(load, b))
                if len(futures) >= self.threads * self.prefetch:
                    break
            while futures:
                yield futures.pop(0).result()
                nxt = next(it, None)
                if nxt is not None:
                    futures.append(ex.submit(load, nxt))
