"""
Tạo placeholder assets (gun, 3 backgrounds) bằng Pygame drawing.
Chạy: python generate_assets.py
"""

import os
import pygame
import numpy as np
from PIL import Image, ImageDraw

def create_gun_sprite(width=100, height=80):
    """Vẽ gun sprite đơn giản (cartoon style)."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    
    # Thân súng (màu đen)
    draw.rectangle([20, 40, 70, 50], fill=(30, 30, 30))
    # Nòng súng (màu xám)
    draw.rectangle([70, 42, 95, 48], fill=(100, 100, 100))
    # Cò súng (màu đỏ)
    draw.rectangle([50, 50, 60, 62], fill=(220, 50, 50))
    # Báng súng (màu nâu)
    draw.rectangle([20, 50, 35, 68], fill=(139, 69, 19))
    
    return img

def create_background(width=1280, height=720, map_id=1):
    """Vẽ background cho 3 map khác nhau."""
    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    
    if map_id == 1:
        # Map 1: Ngày, nền xanh lá nhạt
        # Sky gradient (xanh lá)
        for y in range(height // 2):
            color = int(100 + y * 50 / (height // 2))
            draw.rectangle([0, y, width, y + 1], fill=(100, color, 80))
        
        # Ground (cỏ)
        draw.rectangle([0, height // 2, width, height], fill=(76, 153, 76))
        
        # Thêm mây
        draw.ellipse([100, 80, 200, 130], fill=(200, 200, 200))
        draw.ellipse([500, 100, 650, 150], fill=(200, 200, 200))
        
    elif map_id == 2:
        # Map 2: Chiều tối, nền cam/đỏ (sunset + danger)
        # Sky gradient (cam → tím)
        for y in range(height // 2):
            r = int(255 - y * 100 / (height // 2))
            g = int(140 - y * 40 / (height // 2))
            b = int(80 + y * 80 / (height // 2))
            draw.rectangle([0, y, width, y + 1], fill=(r, g, b))
        
        # Ground (nâu/xám)
        draw.rectangle([0, height // 2, width, height], fill=(60, 50, 50))
        
        # Thêm ảnh bóng tòa nhà
        draw.rectangle([0, height // 3, 200, height], fill=(40, 35, 35))
        draw.rectangle([width - 250, height // 2.5, width, height], fill=(50, 40, 40))
        
    else:  # map_id == 3
        # Map 3: Đêm, nền đen + xám (night nightmare)
        # Sky (đen → xám)
        for y in range(height // 2):
            gray = int(20 + y * 30 / (height // 2))
            draw.rectangle([0, y, width, y + 1], fill=(gray, gray, gray + 10))
        
        # Ground (đen)
        draw.rectangle([0, height // 2, width, height], fill=(20, 20, 30))
        
        # Thêm tòa nhà cao
        draw.rectangle([100, height // 3, 300, height], fill=(30, 30, 40))
        draw.rectangle([width - 400, height // 4, width - 100, height], fill=(35, 35, 45))
        
        # Cửa sổ sáng (vàng)
        for i in range(3):
            for j in range(4):
                draw.rectangle([120 + i*50, height//3 + j*50, 140 + i*50, height//3 + j*50 + 20], 
                             fill=(255, 255, 100))
    
    return img

def main():
    os.makedirs("assets", exist_ok=True)
    
    print("Tạo placeholder assets...")
    
    # Tạo gun
    gun = create_gun_sprite(100, 80)
    gun.save("assets/gun.png")
    print("✓ assets/gun.png")
    
    # Tạo 3 backgrounds
    for map_id in [1, 2, 3]:
        bg = create_background(1280, 720, map_id)
        bg.save(f"assets/bg_map{map_id}.png")
        print(f"✓ assets/bg_map{map_id}.png")
    
    # Fallback: tạo background.png (Map 1)
    bg = create_background(1280, 720, 1)
    bg.save("assets/background.png")
    print("✓ assets/background.png (fallback)")
    
    print("\n✓ Tất cả assets đã tạo xong!")

if __name__ == "__main__":
    main()
