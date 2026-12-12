"""Protect the supplied artwork against accidental redraws or logo drift."""
import hashlib
from pathlib import Path
from PIL import Image

ROOT=Path(__file__).resolve().parents[2]
# Approved source geometry fingerprints; no private document dependency.
GEOMETRY={'nestly-logo.png': ((1583, 358), 'd0db84f56e69e3b44081aa9aef1414a23bb3aad7151b2b43d2647b4f69e9c5c8'), 'nestly-symbol.png': ((540, 378), '5eb1daada044b4adab2eb04071bf4b89652362d6d893596688d7aa00d63a4d38')}

def test_logo_geometry_and_shared_pdf_artwork():
    for name in ('nestly-logo.png','nestly-symbol.png'):
        size,alpha_sha256=GEOMETRY[name]
        for suffix in ('','-dark'):
            current=Image.open(ROOT/'frontend/public/brand'/name.replace('.png',suffix+'.png')).convert('RGBA')
            assert current.size==size
            assert hashlib.sha256(current.getchannel('A').tobytes()).hexdigest()==alpha_sha256
            raw=current.tobytes()
            inks={tuple(raw[i:i+3]) for i in range(0,len(raw),4) if raw[i+3]==255}
            assert ((229,212,243) if suffix else (50,27,72)) in inks
            assert (255,152,85) in inks
        assert (ROOT/'frontend/public/brand'/name).read_bytes()==(ROOT/'backend/finance/assets'/name).read_bytes()

def test_pwa_icon_background_and_maskable_safe_zone():
    for name,size in [('192.png',192),('512.png',512),('maskable.png',512),('apple-touch-icon.png',180)]:
        icon=Image.open(ROOT/'frontend/public/icons'/name).convert('RGB')
        assert icon.size==(size,size)
        assert icon.getpixel((0,0))==(250,246,240)
        if name=='maskable.png':
            # Every painted pixel fits the central 80%-diameter maskable circle.
            for y in range(size):
                for x in range(size):
                    if icon.getpixel((x,y))!=(250,246,240):
                        assert (x-size/2)**2+(y-size/2)**2<=(size*.4)**2
