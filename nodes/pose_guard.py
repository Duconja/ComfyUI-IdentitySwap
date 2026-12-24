"""Preserve the target's landmark layout and reject large pose changes."""

import cv2
import numpy as np
import torch

from .identity_search import angles


def points(face):
    p = np.asarray(getattr(face, "kps", None), dtype=np.float32)
    if p.shape != (5, 2) or not np.isfinite(p).all():
        return None
    return p if np.linalg.norm(p[0] - p[1]) >= 2 else None


def anchored_mask(noise, face, height, width):
    # Soften the sampler mask around the feature triangle. The original
    # compositing mask and the entire hair silhouette remain available.
    p = points(face)
    if p is None:
        return noise
    h, w = noise.shape[-2:]
    scale = np.array([w / width, h / height])
    xy = np.rint((p + 0.5) * scale - 0.5).astype(np.int32)
    span = np.linalg.norm(xy[0] - xy[1])
    anchor = np.zeros((h, w), np.uint8)
    cv2.fillConvexPoly(anchor, cv2.convexHull(xy), 1)
    distance = cv2.distanceTransform(1 - anchor, cv2.DIST_L2, 3)
    weight = np.exp(-0.5 * (distance / max(2, span * 0.23)) ** 2)
    return noise * (1 - 0.56 * torch.from_numpy(weight).to(noise))


def mismatch(target, candidate):
    a, b = points(target), points(candidate)
    if b is None:
        return "face missing"
    if a is None:
        return "invalid source landmarks"
    eye_a, eye_b = a[1] - a[0], b[1] - b[0]
    span = np.linalg.norm(eye_a)
    if not 0.76 <= np.linalg.norm(eye_b) / span <= 1.30:
        return "face scale changed"
    if np.linalg.norm((b - a).mean(0)) > 0.24 * span:
        return "face moved"
    if np.linalg.norm(b - a, axis=1).max() > 0.42 * span:
        return "landmarks moved"

    # Nose displacement relative to the eyes and mouth is signed even on
    # mirrored images. Project along the eye line to compensate for roll.
    def turn(p, eye):
        center = p[[0, 1, 3, 4]].mean(0)
        return np.dot(p[2] - center, eye) / np.dot(eye, eye)

    left, right = turn(a, eye_a), turn(b, eye_b)
    if abs(left - right) > 0.17 or (
        left * right < 0 and min(abs(left), abs(right)) > 0.05
    ):
        return "head direction changed"
    try:
        before, after = angles(a), angles(b)
    except cv2.error:
        return "unreliable pose"
    if not np.isfinite([before, after]).all():
        return "unreliable pose"
    delta = np.abs((after - before + 180) % 360 - 180)
    for name, shift, limit in zip(("pitch", "yaw", "roll"), delta, (17, 14, 12)):
        if shift > limit:
            return f"{name} changed by {shift:.0f} degrees"
    return None
