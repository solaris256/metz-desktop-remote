"""Generate the multi-resolution Windows .ico and README icon PNG for Metz Desktop Remote."""
import math
import os
from PIL import Image, ImageDraw, ImageFilter

S = 1024
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_ICO = os.path.join(ROOT_DIR, "ui", "metz_remote.ico")
OUT_PNG = os.path.join(ROOT_DIR, "assets", "icon.png")


def radial_glow(size, cx, cy, radius, color_rgb, peak_alpha):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = img.load()
    r2 = radius * radius
    x0, x1 = max(0, int(cx - radius)), min(size, int(cx + radius) + 1)
    y0, y1 = max(0, int(cy - radius)), min(size, int(cy + radius) + 1)
    cr, cg, cb = color_rgb
    for y in range(y0, y1):
        dy2 = (y - cy) ** 2
        for x in range(x0, x1):
            d2 = (x - cx) ** 2 + dy2
            if d2 < r2:
                t = 1.0 - math.sqrt(d2) / radius
                a = int(peak_alpha * (t ** 2.2))
                if a > 0:
                    px[x, y] = (cr, cg, cb, a)
    return img


def make_icon():
    os.makedirs(os.path.dirname(OUT_ICO), exist_ok=True)
    os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)

    canvas = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    pad = 58
    rad = 220
    sh = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 18, S - pad, S - pad + 18], radius=rad, fill=(0, 0, 0, 145))
    sh = sh.filter(ImageFilter.GaussianBlur(26))
    canvas.alpha_composite(sh)

    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([pad, pad, S - pad, S - pad], radius=rad, fill=255)

    body = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    bpx = body.load()
    for y in range(pad, S - pad):
        t = (y - pad) / float(S - 2 * pad)
        r = int(34 * (1 - t) + 12 * t)
        g = int(38 * (1 - t) + 14 * t)
        b = int(50 * (1 - t) + 20 * t)
        for x in range(pad, S - pad):
            bpx[x, y] = (r, g, b, 255)

    body.alpha_composite(radial_glow(S, S / 2, pad + 140, 440, (255, 255, 255), 24))
    body.alpha_composite(radial_glow(S, S / 2, S / 2, 390, (225, 29, 72), 55))

    clipped_body = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    clipped_body.paste(body, (0, 0), mask)
    canvas.alpha_composite(clipped_body)

    rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(rim).rounded_rectangle(
        [pad + 3, pad + 3, S - pad - 3, S - pad - 3],
        radius=rad - 3,
        outline=(255, 255, 255, 42),
        width=6,
    )
    canvas.alpha_composite(rim)

    cx, cy = S // 2, S // 2
    r_outer = 326
    well = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(well).ellipse(
        [cx - r_outer - 18, cy - r_outer - 18, cx + r_outer + 18, cy + r_outer + 18],
        fill=(7, 8, 12, 230),
    )
    well = well.filter(ImageFilter.GaussianBlur(10))
    canvas.alpha_composite(well)

    ring_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(ring_mask).ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], fill=255)
    ring_grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    rpx = ring_grad.load()
    for y in range(cy - r_outer, cy + r_outer + 1):
        t = (y - (cy - r_outer)) / float(2 * r_outer)
        r = int(58 * (1 - t) + 25 * t)
        g = int(64 * (1 - t) + 28 * t)
        b = int(80 * (1 - t) + 38 * t)
        for x in range(cx - r_outer, cx + r_outer + 1):
            rpx[x, y] = (r, g, b, 255)
    ring_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ring_layer.paste(ring_grad, (0, 0), ring_mask)
    canvas.alpha_composite(ring_layer)

    ring_rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(ring_rim).ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], outline=(255, 255, 255, 62), width=5)
    canvas.alpha_composite(ring_rim)

    d = ImageDraw.Draw(canvas)
    chev_color = (226, 232, 240, 235)
    cw, arm, dist = 18, 36, 236
    d.line([(cx - arm, cy - dist + 18), (cx, cy - dist - 18), (cx + arm, cy - dist + 18)], fill=chev_color, width=cw, joint="curve")
    d.line([(cx - arm, cy + dist - 18), (cx, cy + dist + 18), (cx + arm, cy + dist - 18)], fill=chev_color, width=cw, joint="curve")
    d.line([(cx - dist + 18, cy - arm), (cx - dist - 18, cy), (cx - dist + 18, cy + arm)], fill=chev_color, width=cw, joint="curve")
    d.line([(cx + dist - 18, cy - arm), (cx + dist + 18, cy), (cx + dist - 18, cy + arm)], fill=chev_color, width=cw, joint="curve")

    r_moat = 152
    d.ellipse([cx - r_moat, cy - r_moat, cx + r_moat, cy + r_moat], fill=(10, 11, 16, 255))
    canvas.alpha_composite(radial_glow(S, cx, cy, 210, (244, 63, 94), 105))

    r_core = 128
    core_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(core_mask).ellipse([cx - r_core, cy - r_core, cx + r_core, cy + r_core], fill=255)
    core_grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cpx = core_grad.load()
    for y in range(cy - r_core, cy + r_core + 1):
        t = (y - (cy - r_core)) / float(2 * r_core)
        r = int(248 * (1 - t) + 185 * t)
        g = int(62 * (1 - t) + 16 * t)
        b = int(98 * (1 - t) + 55 * t)
        for x in range(cx - r_core, cx + r_core + 1):
            cpx[x, y] = (r, g, b, 255)
    core_layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    core_layer.paste(core_grad, (0, 0), core_mask)
    canvas.alpha_composite(core_layer)

    core_rim = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(core_rim).ellipse([cx - r_core, cy - r_core, cx + r_core, cy + r_core], outline=(255, 210, 220, 88), width=5)
    canvas.alpha_composite(core_rim)

    d = ImageDraw.Draw(canvas)
    pr, pw = 54, 18
    d.arc([cx - pr, cy - pr + 4, cx + pr, cy + pr + 4], start=-50, end=230, fill=(255, 255, 255, 248), width=pw)
    d.line([(cx, cy - pr - 12), (cx, cy + 2)], fill=(255, 255, 255, 248), width=pw)
    cap_r = pw // 2
    for px_c, py_c in [(cx, cy - pr - 12), (cx, cy + 2)]:
        d.ellipse([px_c - cap_r, py_c - cap_r, px_c + cap_r, py_c + cap_r], fill=(255, 255, 255, 248))

    canvas.resize((512, 512), Image.LANCZOS).save(OUT_PNG)
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    canvas.save(OUT_ICO, format="ICO", sizes=sizes)
    print(f"Generated:\n  {OUT_ICO}\n  {OUT_PNG}")


if __name__ == "__main__":
    make_icon()
