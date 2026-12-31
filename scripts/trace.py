"""Render a fixed-coordinate, arc-length reveal over matched stills."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

import cv2 as cv
import numpy as np


def resample(points, count):
    p = np.array(points, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2 or not np.isfinite(p).all():
        raise ValueError("Expected finite [x, y] points")
    d = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
    if len(d) < 2 or d[-1] == 0:
        raise ValueError("Stroke needs at least two distinct points")
    return np.column_stack([np.interp(np.linspace(0, d[-1], count), d, v) for v in p.T])


def align(im, src, dst, size):
    # Least squares complex scale + translation, no shear or reflection.
    def complex_xy(points):
        x, y = np.asarray(points, dtype=float).T
        return x + 1j*y
    a, b = map(complex_xy, (src, dst))
    if len(a) != len(b) or len(a) < 2 or np.ptp(a.real)+np.ptp(a.imag) == 0:
        raise ValueError("Need matching, distinct anchors")
    k, offset = np.linalg.lstsq(np.stack([a, np.ones_like(a)], 1), b, rcond=None)[0]
    print("Anchor error, max px:", round(float(np.max(abs(k*a+offset-b))), 2))
    M = np.array([[k.real, -k.imag, offset.real], [k.imag, k.real, offset.imag]])
    w, h = size
    corners = np.array([[0, 0, 1], [w-1, 0, 1], [0, h-1, 1], [w-1, h-1, 1]])
    if abs(k) < 1e-8:
        raise ValueError("Degenerate transform")
    bounds = corners @ cv.invertAffineTransform(M).T
    if np.any(bounds < -1e-4) or np.any(bounds > np.array(im.shape[1::-1])-1+1e-4):
        raise ValueError("Uncovered canvas: use a wider plate or change anchors")
    return cv.warpAffine(im, M, size, flags=cv.INTER_CUBIC)


def scene(file):
    cfg = json.loads(file.read_text(encoding="utf-8-sig"))
    w, h = cfg["size"]
    fps = cfg["fps"]
    if min(w, h, fps) <= 0 or w % 2 or h % 2:
        raise ValueError("Use positive fps and even dimensions")
    layers, paths, ends = [], [], [0.]
    for shot in cfg["shots"]:
        if shot["end"] <= ends[-1]:
            raise ValueError("Shot end times must increase")
        im = cv.imdecode(np.fromfile(file.parent / shot["image"], np.uint8), cv.IMREAD_COLOR)
        if im is None:
            raise ValueError(shot["image"])
        if "anchors" in shot:
            im = align(im, *shot["anchors"], (w, h))
        else:
            scale = max(w/im.shape[1], h/im.shape[0])
            im = cv.resize(im, None, fx=scale, fy=scale, interpolation=cv.INTER_CUBIC)
            y, x = (im.shape[0]-h)//2, (im.shape[1]-w)//2
            im = im[y:y+h, x:x+w].copy()
        layers.append(im)
        ends.append(shot["end"])
    for stroke in cfg["strokes"]:
        start, end = stroke["time"]
        if not 0 <= start < end <= ends[-1]:
            raise ValueError("Invalid stroke timing")
        p = resample(stroke["points"], 2049)
        if paths and np.linalg.norm(paths[-1][2][-1]-p[0]) < 1 and start > paths[-1][1]+1/fps:
            print("Check pause at", start)
        paths.append((start, end, p))
    return cfg, layers, paths, ends


def frame(scene_data, t):
    cfg, layers, paths, ends = scene_data
    i = int(np.clip(np.searchsorted(ends, t, side="right")-1, 0, len(layers)-1))
    out = layers[i].copy()
    fade = min(cfg.get("fade", .14), ends[i+1]-ends[i])
    if i+1 < len(layers) and fade > 0:
        a = np.clip(1-(ends[i+1]-t)/fade, 0., 1.)
        if a > 0:
            cv.addWeighted(out, 1-a, layers[i+1], a, 0, dst=out)
    mask = np.zeros(out.shape[:2], np.uint8)
    tips = []
    for start, end, p in paths:
        if t < start:
            continue
        n = round(min(1., (t-start)/(end-start))*(len(p)-1))
        cv.polylines(mask, [np.int32(np.rint(p[:n+1]*16))], False, 255,
                     cfg.get("width", 2), cv.LINE_AA, 4)
        if t < end:
            tips.append(tuple(np.int32(np.rint(p[n]))))
    shadow = cv.GaussianBlur(mask, (13, 13), 2.5)
    out = cv.subtract(out, cv.cvtColor(shadow//2, cv.COLOR_GRAY2BGR))
    alpha = mask.astype("float32") / 255
    ink = np.full_like(out, cfg.get("rgb", [255, 252, 240])[::-1])
    out = cv.blendLinear(out, ink, 1-alpha, alpha)
    for x, y in tips:
        cv.circle(out, (int(x), int(y)), cfg.get("width", 2)+1, (255,255,255), -1, cv.LINE_AA)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--at", type=float)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    data = scene(args.plan)
    cfg, _, _, ends = data
    out = args.output
    if out.exists():
        raise FileExistsError(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if args.at is not None:
        if out.suffix.lower() != ".png" or not 0 <= args.at <= ends[-1]:
            parser.error("Use PNG and a timestamp in the film")
        cv.imencode(".png", frame(data, args.at))[1].tofile(out)
        return
    if out.suffix.lower() != ".mp4":
        parser.error("Use MP4 for video")
    fps = cfg["fps"]
    frames = round(ends[-1]*fps)
    w, h = cfg["size"]
    cmd = [args.ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{w}x{h}", "-r", str(fps), "-i", "pipe:0"]
    if cfg.get("audio"):
        cmd += ["-i", str(args.plan.parent/cfg["audio"]), "-map", "0:v", "-map", "1:a:0",
                "-af", "apad", "-c:a", "aac", "-b:a", "224k"]
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        movie = Path(tmp)/"render.mp4"
        cmd += ["-t", str(frames/fps), "-c:v", "libx264", "-crf", "15", "-pix_fmt",
                "yuv420p", "-movflags", "+faststart", str(movie)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for j in range(frames):
                proc.stdin.write(frame(data, j/fps).tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError("FFmpeg failed")
        os.replace(movie, out)


if __name__ == "__main__":
    main()

