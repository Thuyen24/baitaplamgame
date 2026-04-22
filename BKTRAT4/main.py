"""
Một lần chạy: cửa sổ pygame (game) + luồng webcam MediaPipe (không mở cửa sổ OpenCV).
Tuỳ chọn: xem camera trong khung nhỏ góc trái dưới (PIP, không che tâm ngắm).

Chạy: python main.py
Không webcam: python main.py --no-camera
"""

from __future__ import annotations

import argparse
import sys
import os
import threading

# Fix encoding issue trên Windows
if sys.stdout.encoding and 'utf' not in sys.stdout.encoding.lower():
    sys.stdout.reconfigure(encoding='utf-8')

from game_receiver_pygame import run_game


def parse_args():
    p = argparse.ArgumentParser(description="Z-Hand Survival - Hand Gesture Zombie Game", 
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument(
        "--windowed",
        action="store_true",
        help="Windowed mode instead of fullscreen.",
    )
    p.add_argument("--w", type=int, default=1280, help="Width when --windowed.")
    p.add_argument("--h", type=int, default=720, help="Height when --windowed.")
    p.add_argument(
        "--pip-w",
        type=int,
        default=320,
        help="Hand view frame width (PIP).",
    )
    p.add_argument("--pip-h", type=int, default=180, help="Hand view frame height (16:9).")
    p.add_argument(
        "--unlock-stages",
        action="store_true",
        help="Auto unlock stages 2-3 (every 1:30, keep revolver+30 ammo, still has boss).",
    )
    p.add_argument(
        "--no-camera",
        action="store_true",
        help="Disable MediaPipe; use keyboard / UDP mode.",
    )
    p.add_argument("--cam", type=int, default=0, help="Camera index")
    p.add_argument("--no-pip", action="store_true", help="Hide hand view frame.")
    p.add_argument("--port", type=int, default=5005, help="UDP port")
    p.add_argument(
        "--allow-fist-shoot",
        dest="allow_fist_shoot",
        action="store_true",
        help="Allow fist gesture to shoot (default: only two fingers + middle).",
    )
    p.add_argument("--cooldown-fire-ms", type=int, default=52, help="Fire cooldown in ms")
    p.add_argument("--cooldown-reload-ms", type=int, default=620, help="Reload cooldown in ms")
    p.add_argument("--smooth-k", type=int, default=5, help="Smoothing factor")
    p.add_argument("--aim-send-ms", type=int, default=22, help="Aim update interval in ms")
    p.add_argument(
        "--swap-hands",
        dest="swap_hands",
        action="store_true",
        help="Mirror hand detection left/right if needed.",
    )
    return p.parse_args()


def main():
    args = parse_args()
    stop = threading.Event()

    if args.no_camera:
        run_game(args, stop_event=stop, window_title="Z-Hand Survival")
        return

    preview = None
    if not args.no_pip:
        preview = {"lock": threading.Lock(), "bgr": None}

    # Webcam + MediaPipe chạy sau khi Pygame đã tạo cửa sổ (tránh xung đột camera/SDL trên Windows).
    camera_options = {
        "cam": args.cam,
        "allow_fist_shoot": args.allow_fist_shoot,
        "cooldown_fire_ms": args.cooldown_fire_ms,
        "cooldown_reload_ms": args.cooldown_reload_ms,
        "smooth_k": args.smooth_k,
        "aim_send_ms": args.aim_send_ms,
        "preview_size": (max(80, args.pip_w), max(45, args.pip_h)),
        "swap_hands": args.swap_hands,
    }

    run_game(
        args,
        camera_options=camera_options,
        preview_dict=preview,
        stop_event=stop,
        window_title="Z-Hand Survival",
        show_pip=preview is not None,
        pip_size=(max(80, args.pip_w), max(45, args.pip_h)),
        show_menu=True,  # Enable professional menu
    )


if __name__ == "__main__":
    main()
