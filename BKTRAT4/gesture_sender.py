import argparse
import os
import socket
import threading
import time
import urllib.request
from collections import deque
from typing import Callable, Dict, Optional

import cv2
import mediapipe as mp
import numpy as np


def clamp01(x: float) -> float:
    return 0.0 if x < 0.0 else 1.0 if x > 1.0 else x


def dist(a, b) -> float:
    return float(np.linalg.norm(np.array(a, dtype=np.float32) - np.array(b, dtype=np.float32)))


def finger_extended(lm, tip_i: int, pip_i: int, mcp_i: int, wrist_i: int = 0) -> bool:
    """
    Heuristic: a finger is considered extended if tip is farther from wrist than pip and mcp.
    This is orientation-robust and works decently for a demo.
    Tuned thresholds cho nhạy hơn (0.01 thay vì 0.015, 0.015 thay vì 0.02).
    """
    wrist = (lm[wrist_i].x, lm[wrist_i].y)
    tip = (lm[tip_i].x, lm[tip_i].y)
    pip = (lm[pip_i].x, lm[pip_i].y)
    mcp = (lm[mcp_i].x, lm[mcp_i].y)

    d_tip = dist(tip, wrist)
    d_pip = dist(pip, wrist)
    d_mcp = dist(mcp, wrist)
    # Tuned: giảm threshold từ 0.015/0.02 → 0.01/0.015 để nhạy hơn
    return (d_tip > d_pip + 0.01) and (d_tip > d_mcp + 0.015)


def thumb_extended(lm) -> bool:
    """
    Thumb is tricky; use a simple distance-to-wrist heuristic plus thumb IP vs MCP.
    Tuned thresholds: 0.008 thay vì 0.01, 0.012 thay vì 0.015.
    """
    wrist = (lm[0].x, lm[0].y)
    tip = (lm[4].x, lm[4].y)
    ip = (lm[3].x, lm[3].y)
    mcp = (lm[2].x, lm[2].y)
    # Tuned: giảm threshold để nhạy hơn
    return (dist(tip, wrist) > dist(ip, wrist) + 0.008) and (dist(tip, wrist) > dist(mcp, wrist) + 0.012)


def classify_gesture(lm):
    # Landmarks indices:
    # thumb: 2(mcp),3(ip),4(tip)
    # index: 5(mcp),6(pip),8(tip)
    # middle: 9(mcp),10(pip),12(tip)
    # ring: 13(mcp),14(pip),16(tip)
    # pinky: 17(mcp),18(pip),20(tip)
    thumb = thumb_extended(lm)
    index = finger_extended(lm, tip_i=8, pip_i=6, mcp_i=5)
    middle = finger_extended(lm, tip_i=12, pip_i=10, mcp_i=9)
    ring = finger_extended(lm, tip_i=16, pip_i=14, mcp_i=13)
    pinky = finger_extended(lm, tip_i=20, pip_i=18, mcp_i=17)

    extended = [thumb, index, middle, ring, pinky]
    count = sum(1 for x in extended if x)

    # Hình 2 — nạp đạn: xòe bàn tay (trỏ + giữa + áp út + út đều duỗi; ngón cái tuỳ).
    # Tuned: tăng confidence 0.88 → 0.92
    if index and middle and ring and pinky:
        return "OPEN_PALM", 0.92

    # Hình 1 — bắn: súng ngón (trỏ + giữa duỗi; áp út + út gập; ngón cái duỗi hay gập đều được).
    # Tuned: tăng confidence 0.86 → 0.90
    if index and middle and (not ring) and (not pinky):
        return "TWO_FINGERS", 0.90

    # Nắm tay: không gán bắn/nạp (tránh nhầm với xòe/chụm).
    # Tuned: tăng confidence từ 0.72/0.58 → 0.80/0.70
    if (not index) and (not middle) and (not ring) and (not pinky) and (count <= 1):
        return "FIST", clamp01(0.80 if not thumb else 0.70)

    return "OTHER", 0.25


def is_shoot(label: str, allow_fist_alternate: bool) -> bool:
    """Mặc định: TWO_FINGERS (hình 1). Tuỳ chọn --allow-fist-shoot: thêm nắm tay."""
    if label == "TWO_FINGERS":
        return True
    return bool(allow_fist_alternate and label == "FIST")


def is_reload_edge(label: str, prev_label: str) -> bool:
    """Roadmap Day 1: xòe tay → nạp (cạnh lên OPEN_PALM)."""
    return label == "OPEN_PALM" and prev_label != "OPEN_PALM"


def majority_label(labels):
    counts = {}
    for x in labels:
        counts[x] = counts.get(x, 0) + 1
    return max(counts.items(), key=lambda kv: kv[1])[0]


def ensure_hand_model(model_path: str) -> str:
    """
    MediaPipe (pip) bản mới chủ yếu expose Tasks API và cần file model .task.
    Tự tải nếu chưa có để chạy demo "out of the box".
    """
    # Nếu file đã có và đủ lớn thì dùng luôn.
    # (Model .task thường vài MB; file quá nhỏ thường là tải lỗi/trang HTML.)
    try:
        if os.path.isfile(model_path) and os.path.getsize(model_path) > 1_000_000:
            return model_path
    except OSError:
        pass

    url = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
    tmp_path = model_path + ".download"
    print(f"Downloading hand_landmarker.task to: {model_path}")
    urllib.request.urlretrieve(url, tmp_path)
    # Replace atomically-ish
    try:
        if os.path.getsize(tmp_path) <= 1_000_000:
            raise RuntimeError("Downloaded model file looks too small; download failed.")
        if os.path.exists(model_path):
            os.remove(model_path)
        os.replace(tmp_path, model_path)
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass
    return model_path


def draw_hand_landmarks(frame_bgr, landmarks):
    h, w = frame_bgr.shape[:2]
    pts = []
    for lm in landmarks:
        x = int(lm.x * w)
        y = int(lm.y * h)
        pts.append((x, y))
        cv2.circle(frame_bgr, (x, y), 3, (0, 255, 0), -1, lineType=cv2.LINE_AA)

    # Kết nối kiểu MediaPipe Hands (subset đủ rõ)
    edges = [
        (0, 1),
        (1, 2),
        (2, 3),
        (3, 4),
        (0, 5),
        (5, 6),
        (6, 7),
        (7, 8),
        (0, 9),
        (9, 10),
        (10, 11),
        (11, 12),
        (0, 13),
        (13, 14),
        (14, 15),
        (15, 16),
        (0, 17),
        (17, 18),
        (18, 19),
        (19, 20),
        (5, 9),
        (9, 13),
        (13, 17),
    ]
    for a, b in edges:
        cv2.line(frame_bgr, pts[a], pts[b], (0, 200, 255), 2, lineType=cv2.LINE_AA)


def hand_tracker_loop(
    sink: Callable[[str], None],
    *,
    stop_event: Optional[threading.Event] = None,
    cam: int = 0,
    show_window: bool = True,
    preview_dict: Optional[Dict] = None,
    preview_size: tuple = (440, 248),
    cooldown_fire_ms: int = 52,
    cooldown_reload_ms: int = 620,
    smooth_k: int = 5,
    aim_send_ms: int = 22,
    allow_fist_shoot: bool = False,
    swap_hands: bool = False,
    model_path: str = "hand_landmarker.task",
) -> None:
    """
    Chỉ một tay: cùng tay vừa WRIST (cổ tay → trượt dọc vạch) vừa AIM / FIRE / RELOAD.
    Gửi: AIM x y | WRIST x | FIRE | RELOAD qua sink().
    swap_hands: đảo trục ngang (cổ tay + đầu ngón ngắm) nếu cảm giác trái/phải ngược.
    """
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        raise RuntimeError("Không mở được webcam. Thử cam khác hoặc kiểm tra quyền camera.")

    model_path = ensure_hand_model(model_path)
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision as mp_vision

    base_options = mp_python.BaseOptions(model_asset_path=model_path)
    options = mp_vision.HandLandmarkerOptions(
        base_options=base_options,
        running_mode=mp_vision.RunningMode.VIDEO,
        num_hands=1,
        min_hand_detection_confidence=0.42,
        min_hand_presence_confidence=0.42,
        min_tracking_confidence=0.42,
    )
    landmarker = mp_vision.HandLandmarker.create_from_options(options)

    labels_q = deque(maxlen=max(3, smooth_k))
    last_fire = 0.0
    last_reload = 0.0
    last_aim_send = 0.0
    last_wrist_send = 0.0
    last_wrist_n = 0.5
    prev_stable = "OTHER"
    fire_cd = cooldown_fire_ms / 1000.0
    reload_cd = cooldown_reload_ms / 1000.0
    aim_interval = aim_send_ms / 1000.0

    # Set window size larger - 1280x720 instead of small 440x248
    if show_window:
        cv2.namedWindow("Gesture Sender", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("Gesture Sender", 1280, 720)

    try:
        while True:
            if stop_event is not None and stop_event.is_set():
                break

            ok, frame = cap.read()
            if not ok:
                break

            frame = cv2.flip(frame, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb = np.ascontiguousarray(rgb)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            ts_ms = int(time.time() * 1000)

            res = landmarker.detect_for_video(mp_image, ts_ms)
            now = time.time()

            n_h = len(res.hand_landmarks) if res.hand_landmarks else 0

            label = "OTHER"
            conf = 0.0
            mode_txt = "1 tay"

            if n_h >= 1 and res.hand_landmarks:
                lone = res.hand_landmarks[0]
                draw_hand_landmarks(frame, lone)
                raw_wx = lone[0].x
                raw_ax, raw_ay = lone[8].x, lone[8].y
                if swap_hands:
                    raw_wx = 1.0 - raw_wx
                    raw_ax = 1.0 - raw_ax
                if now - last_wrist_send >= aim_interval:
                    last_wrist_n = clamp01(raw_wx)
                    sink(f"WRIST {last_wrist_n:.3f}")
                    last_wrist_send = now
                label, conf = classify_gesture(lone)
                if now - last_aim_send >= aim_interval:
                    sink(f"AIM {clamp01(raw_ax):.3f} {clamp01(raw_ay):.3f}")
                    last_aim_send = now
            else:
                if now - last_wrist_send >= aim_interval:
                    sink(f"WRIST {last_wrist_n:.3f}")
                    last_wrist_send = now

            labels_q.append(label)
            stable = majority_label(labels_q) if len(labels_q) >= 2 else label

            can_fire = n_h >= 1
            if can_fire and is_shoot(stable, allow_fist_shoot):
                if now - last_fire >= fire_cd:
                    sink(f"FIRE {conf:.2f}")
                    last_fire = now

            can_reload = can_fire
            if can_reload and is_reload_edge(stable, prev_stable):
                if now - last_reload >= reload_cd:
                    sink(f"RELOAD {conf:.2f}")
                    last_reload = now

            prev_stable = stable

            cv2.putText(
                frame,
                f"{mode_txt} | {label} conf={conf:.2f}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 255, 0) if stable != "OTHER" else (200, 200, 200),
                2,
                cv2.LINE_AA,
            )
            cv2.putText(
                frame,
                "1 tay: co tay di chuyen + ngon tro/ngam (2 ngon ban, xoe tay nap) | q thoat",
                (10, 58),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.48,
                (255, 255, 255),
                2,
                cv2.LINE_AA,
            )

            if preview_dict is not None:
                pw, ph = preview_size
                small = cv2.resize(frame, (pw, ph), interpolation=cv2.INTER_AREA)
                lock = preview_dict.get("lock")
                if lock is not None:
                    with lock:
                        preview_dict["bgr"] = small.copy()
                else:
                    preview_dict["bgr"] = small.copy()

            if show_window:
                cv2.imshow("Gesture Sender", frame)
                k = cv2.waitKey(1) & 0xFF
                if k == ord("q"):
                    break
    finally:
        cap.release()
        if show_window:
            try:
                cv2.destroyAllWindows()
            except Exception:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=5005)
    ap.add_argument("--cam", type=int, default=0)
    ap.add_argument("--cooldown_fire_ms", type=int, default=52)
    ap.add_argument("--cooldown_reload_ms", type=int, default=620)
    ap.add_argument("--smooth_k", type=int, default=5)
    ap.add_argument("--aim_send_ms", type=int, default=22)
    ap.add_argument(
        "--allow-fist-shoot",
        dest="allow_fist_shoot",
        action="store_true",
        help="Thêm cử chỉ nắm tay để bắn (mặc định chỉ trỏ+giữa như hình mẫu).",
    )
    ap.add_argument(
        "--swap-hands",
        dest="swap_hands",
        action="store_true",
        help="Đảo trục ngang (cổ tay + ngắm) nếu trái/phải ngược với gương webcam.",
    )
    args = ap.parse_args()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    target = (args.host, args.port)

    def sink(msg: str):
        sock.sendto(msg.encode("utf-8"), target)

    hand_tracker_loop(
        sink,
        stop_event=None,
        cam=args.cam,
        show_window=True,
        preview_dict=None,
        cooldown_fire_ms=args.cooldown_fire_ms,
        cooldown_reload_ms=args.cooldown_reload_ms,
        smooth_k=args.smooth_k,
        aim_send_ms=args.aim_send_ms,
        allow_fist_shoot=args.allow_fist_shoot,
        swap_hands=args.swap_hands,
    )


if __name__ == "__main__":
    main()
