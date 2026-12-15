"""Tạo icon.ico nhiều kích thước từ logo.jpg."""
from PIL import Image

SOURCE = "photosIcon.png"
OUTPUT = "icon.ico"
SIZES = [16, 24, 32, 48, 64, 128, 256]

src = Image.open(SOURCE).convert("RGBA")

# Pillow tự resize ảnh gốc xuống từng kích thước trong `sizes`
img = src.resize((256, 256), Image.Resampling.LANCZOS)
img.save(OUTPUT, format="ICO", sizes=[(s, s) for s in SIZES])
print(f"Created {OUTPUT} with sizes: {SIZES}")
