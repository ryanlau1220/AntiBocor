"""OpenCV corrections for photographed evidence. PIL images in and out.

A correction is a recorded transform (page corners, rotation, flip) plus the
steps that explain it. ``derive`` recomputes the corrected copy from the
untouched original, so derived copies never need to be stored.
"""
from math import atan2, degrees, hypot

import cv2
import numpy as np
from PIL import Image
import zxingcpp

WHITE = (255, 255, 255)


def page_outline(image: Image.Image) -> list[list[float]] | None:
    """Corners (tl, tr, br, bl) of a photographed page, or None when there is no tilted page outline."""
    gray = np.asarray(image.convert("L"))
    scale = 1000 / max(gray.shape)
    small = cv2.resize(gray, (round(gray.shape[1] * scale), round(gray.shape[0] * scale)), interpolation=cv2.INTER_AREA)
    edges = cv2.Canny(cv2.GaussianBlur(small, (5, 5), 0), 30, 100)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    height, width = small.shape
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        quad = cv2.approxPolyDP(contour, 0.02 * cv2.arcLength(contour, True), True)
        if len(quad) != 4 or not cv2.isContourConvex(quad) or cv2.contourArea(quad) < 0.3 * width * height:
            continue
        points = quad.reshape(4, 2).astype(float)
        (x0, y0), (x1, y1) = points.min(0), points.max(0)
        bounds = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
        # A screenshot, crop or chat bubble is an axis-aligned rectangle: every corner sits on a bounding-box corner.
        offset = max(np.hypot(*(bounds - point).T).min() for point in points)
        if offset <= 0.01 * max(width, height):
            continue
        total, difference = points.sum(1), points[:, 1] - points[:, 0]
        ordered = [points[total.argmin()], points[difference.argmin()], points[total.argmax()], points[difference.argmax()]]
        return [[round(float(x) / scale, 1), round(float(y) / scale, 1)] for x, y in ordered]
    return None


def skew_from_boxes(boxes) -> tuple[float, bool]:
    """Width-weighted top-edge angle of long text lines, and whether most lines run vertically."""
    boxes = np.asarray(boxes if boxes is not None else [], dtype=float).reshape(-1, 4, 2)
    angles, weights, tall = [], [], 0
    for tl, tr, _, bl in boxes:
        width, height = hypot(*(tr - tl)), hypot(*(bl - tl))
        tall += height > 1.5 * width
        if width >= 3 * height and width >= 40:
            angles.append(degrees(atan2(tr[1] - tl[1], tr[0] - tl[0])))
            weights.append(width)
    skew = float(np.average(angles, weights=weights)) if angles else 0.0
    return skew, tall > len(boxes) / 2


def _code_rotation(image: Image.Image) -> int | None:
    found = [code.rotation for code in zxingcpp.read_barcodes(image.convert("L")) if code.text]
    return found[0] if found else None


def correction(image: Image.Image, *, code_rotation: int | None, boxes) -> dict:
    """Choose the transform for the corrected copy. ``code_rotation`` is the printed code's rotation on the original."""
    corners = page_outline(image)
    steps, rotation = [], 0.0
    if corners:
        steps.append("Perspective corrected from the page outline")
        flattened = _code_rotation(derive(image, {"corners": corners, "rotation": 0, "flip": False}, normalise=False))
        # Geometric corner ordering leaves only a quarter-turn residual when the flattened copy does not decode.
        found = flattened if flattened is not None else None if code_rotation is None else round(code_rotation / 90) * 90
        if found is not None and found % 360:
            rotation = float(found % 360 - 360 if found % 360 > 180 else found % 360)
            steps.append(f"Rotated {rotation:+.0f}° using the printed code")
    elif code_rotation is not None:
        if code_rotation:
            rotation = float(code_rotation)
            steps.append(f"Rotated {rotation:+.0f}° using the printed code")
    else:
        skew, vertical = skew_from_boxes(boxes)
        if vertical:
            rotation = 90.0
            steps.append("Turned 90° (vertical text lines)")
        elif abs(skew) >= 0.5:
            rotation = max(-30.0, min(30.0, round(skew, 1)))
            steps.append(f"Deskewed {rotation:+.1f}° from text lines")
    steps.append("Illumination and contrast normalised")
    return {"corners": corners, "rotation": rotation, "flip": False, "steps": steps}


def _rotate(array: np.ndarray, angle: float) -> np.ndarray:
    quarter = {90: cv2.ROTATE_90_COUNTERCLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_CLOCKWISE}
    if angle % 90 == 0:
        turn = int(angle) % 360
        return cv2.rotate(array, quarter[turn]) if turn else array
    height, width = array.shape[:2]
    centre = (width / 2, height / 2)
    matrix = cv2.getRotationMatrix2D(centre, angle, 1)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    size = (int(height * sin + width * cos), int(height * cos + width * sin))
    matrix[0, 2] += size[0] / 2 - centre[0]
    matrix[1, 2] += size[1] / 2 - centre[1]
    return cv2.warpAffine(array, matrix, size, flags=cv2.INTER_CUBIC, borderValue=WHITE)


def _normalise(array: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(array, cv2.COLOR_RGB2GRAY)
    k = max(15, min(gray.shape) // 40) | 1
    background = cv2.medianBlur(cv2.morphologyEx(gray, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))), k)
    flat = cv2.divide(gray, background, scale=255)
    return cv2.cvtColor(cv2.createCLAHE(2.0, (8, 8)).apply(flat), cv2.COLOR_GRAY2RGB)


def derive(image: Image.Image, transform: dict, *, normalise: bool = True) -> Image.Image:
    """Recompute the corrected copy: perspective, rotation, optional 180° flip, then illumination and contrast."""
    array = np.asarray(image.convert("RGB"))
    if transform.get("corners"):
        tl, tr, br, bl = np.float32(transform["corners"])
        width = round(max(hypot(*(tr - tl)), hypot(*(br - bl))))
        height = round(max(hypot(*(bl - tl)), hypot(*(br - tr))))
        target = np.float32([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]])
        matrix = cv2.getPerspectiveTransform(np.float32([tl, tr, br, bl]), target)
        array = cv2.warpPerspective(array, matrix, (width, height), flags=cv2.INTER_CUBIC, borderValue=WHITE)
    if transform.get("rotation"):
        array = _rotate(array, transform["rotation"])
    if transform.get("flip"):
        array = cv2.rotate(array, cv2.ROTATE_180)
    return Image.fromarray(_normalise(array) if normalise else np.ascontiguousarray(array))
