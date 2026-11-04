"""Backbones for the Step-1 benchmark. All are ImageNet-pretrained and re-headed for our classes."""
from __future__ import annotations

import torch.nn as nn
from torchvision import models as tvm

from . import config as C

N = len(C.CLASSES)

# name -> (builder, weights, role)
REGISTRY = {
    "mobilenet_v3_small": (tvm.mobilenet_v3_small, tvm.MobileNet_V3_Small_Weights.DEFAULT, "edge"),
    "mobilenet_v3_large": (tvm.mobilenet_v3_large, tvm.MobileNet_V3_Large_Weights.DEFAULT, "edge"),
    "efficientnet_b0": (tvm.efficientnet_b0, tvm.EfficientNet_B0_Weights.DEFAULT, "edge"),
    "resnet18": (tvm.resnet18, tvm.ResNet18_Weights.DEFAULT, "edge"),
    "resnet50": (tvm.resnet50, tvm.ResNet50_Weights.DEFAULT, "reference"),
}


def build(name: str, pretrained: bool = True) -> nn.Module:
    fn, weights, _ = REGISTRY[name]
    m = fn(weights=weights if pretrained else None)
    if name.startswith("mobilenet_v3"):
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, N)
    elif name.startswith("efficientnet"):
        m.classifier[-1] = nn.Linear(m.classifier[-1].in_features, N)
    else:
        m.fc = nn.Linear(m.fc.in_features, N)
    return m


def gradcam_target_layer(name: str, m: nn.Module) -> nn.Module:
    if name.startswith("resnet"):
        return m.layer4[-1]
    return m.features[-1]
