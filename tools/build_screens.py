import glob, json, os, sys
from PIL import Image

src = sys.argv[1]
out = os.path.join(os.path.dirname(__file__), '..', 'images', 'screens')
widths = {'iphone': (300, 600), 'ipad': (340, 680), 'duo-inner': (480, 960), 'duo-cover': (300, 600), 'watch': (200, 400)}
manifest = {}
for device, (small, large) in widths.items():
    os.makedirs(os.path.join(out, device), exist_ok=True)
    items = []
    for path in sorted(glob.glob(os.path.join(src, device, 'bezel', '*.png'))):
        name = os.path.splitext(os.path.basename(path))[0]
        image = Image.open(path).convert('RGBA')
        w, h = image.size
        for width in (small, large):
            resized = image.resize((width, round(h * width / w)), Image.LANCZOS)
            resized.save(os.path.join(out, device, f'{name}-{width}.webp'), 'WEBP', quality=82, method=6)
        items.append({'name': name, 'width': small, 'height': round(h * small / w)})
    manifest[device] = items
json.dump(manifest, open(os.path.join(out, 'manifest.json'), 'w'), indent=1)
print({k: len(v) for k, v in manifest.items()})
