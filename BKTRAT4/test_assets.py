"""
Test: load & display assets để kiểm tra.
Chạy: python test_assets.py --display (bỏ qua nếu no-display)
"""

import os
from PIL import Image

def test_assets():
    print("Kiểm tra assets...")
    assets = [
        "assets/gun.png",
        "assets/bg_map1.png",
        "assets/bg_map2.png",
        "assets/bg_map3.png",
        "assets/background.png",
        "assets/zombie.png",
    ]
    
    for asset in assets:
        if os.path.isfile(asset):
            try:
                img = Image.open(asset)
                size = os.path.getsize(asset)
                print(f"✓ {asset:30} | {img.size[0]:5}x{img.size[1]:5} | {size:8} bytes")
            except Exception as e:
                print(f"✗ {asset:30} | Error: {e}")
        else:
            print(f"✗ {asset:30} | Not found")

if __name__ == "__main__":
    test_assets()
