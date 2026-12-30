"""產生程式圖示（網址列小圖示、建立捷徑、安裝檔、手機主畫面都用這一組）：

* icons/icon-512.png、icon-192.png、maskable-512.png、apple-touch-icon.png、favicon-32.png
* favicon.ico（網頁）、packaging/icon.ico（Windows 執行檔與捷徑，含 16～256）

深藍→天藍→青綠的圓角方塊；兩台並排的螢幕，一支滑鼠游標從左邊跨到右邊，下面共用一組鍵盤，
最下面是「資料助秘」標籤。字型 tools/fonts/NotoSansTC-VF.ttf（思源黑體，OFL）。
用法：python tools/make_icon.py
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 1024


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def font(size, weight="Black"):
    for p in (os.path.join(HERE, "tools", "fonts", "NotoSansTC-VF.ttf"), r"C:\Windows\Fonts\msjhbd.ttc"):
        try:
            f = ImageFont.truetype(p, size)
            try:
                f.set_variation_by_name(weight)
            except Exception:
                pass
            return f
        except Exception:
            continue
    return ImageFont.load_default()


def draw(size_px=S, maskable=False, tag=True):
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / S
        c = lerp((20, 48, 120), (30, 120, 220), t / 0.6) if t < 0.6 else lerp((30, 120, 220), (20, 190, 170), (t - 0.6) / 0.4)
        gd.line([(0, y), (S, y)], fill=c + (255,))
    mask = Image.new("L", (S, S), 0)
    if maskable:
        ImageDraw.Draw(mask).rectangle([0, 0, S, S], fill=255)
    else:
        ImageDraw.Draw(mask).rounded_rectangle([40, 40, S - 40, S - 40], radius=220, fill=255)
    img.paste(grad, (0, 0), mask)
    gloss = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(gloss).ellipse([-200, -560, S + 200, 380], fill=(255, 255, 255, 30))
    img = Image.alpha_composite(img, Image.composite(gloss, Image.new("RGBA", (S, S)), mask))
    k = 0.78 if maskable else 1.0

    def T(v):
        return int(S / 2 + (v - S / 2) * k)
    # 兩台螢幕（後面淺色、前面白色）→ 中間一支滑鼠游標跨過去，下面一排鍵盤
    def monitor(x0, y0, x1, y1, face, frame):
        box = [T(x0), T(y0), T(x1), T(y1)]
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([box[0] + 8, box[1] + 20, box[2] + 8, box[3] + 20], radius=int(44 * k), fill=(0, 0, 0, 110))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(box, radius=int(44 * k), fill=frame)
        m = int(26 * k)
        d.rounded_rectangle([box[0] + m, box[1] + m, box[2] - m, box[3] - m], radius=int(22 * k), fill=face)
        cx = (x0 + x1) / 2
        d.polygon([(T(cx - 38), T(y1)), (T(cx + 38), T(y1)), (T(cx + 70), T(y1 + 52)), (T(cx - 70), T(y1 + 52))], fill=frame)
    monitor(120, 190, 500, 480, (120, 190, 245, 255), (255, 255, 255, 255))
    monitor(530, 190, 910, 480, (255, 205, 70, 255), (255, 255, 255, 255))
    d = ImageDraw.Draw(img)
    # 鍵盤
    d.rounded_rectangle([T(200), T(596), T(824), T(800)], radius=int(40 * k), fill=(255, 255, 255, 255))
    for r, n in enumerate((9, 9)):
        for i in range(n):
            x = 232 + i * 63
            d.rounded_rectangle([T(x), T(624 + r * 56), T(x + 48), T(624 + r * 56 + 40)], radius=int(9 * k), fill=(30, 91, 184, 255))
    d.rounded_rectangle([T(350), T(738), T(674), T(776)], radius=int(9 * k), fill=(20, 170, 160, 255))
    # 游標：從左邊螢幕跨到右邊螢幕
    pts = [(0, 0), (0, 246), (58, 192), (98, 284), (142, 264), (102, 176), (180, 176)]
    ox, oy = 452, 290
    out = [(T(ox + x), T(oy + y)) for x, y in pts]
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon([(x + 8, y + 16) for x, y in out], fill=(0, 0, 0, 150))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(img)
    d.line(out + [out[0], out[1]], fill=(255, 255, 255, 255), width=int(34 * k), joint="curve")
    d.polygon(out, fill=(20, 48, 120, 255))
    if tag:
        d.rounded_rectangle([T(327), T(830), T(697), T(938)], radius=int(40 * k), fill=(255, 255, 255, 240))
        d.text((T(512), T(884)), "資料助秘", font=font(int(82 * k)), fill=(20, 48, 120, 255), anchor="mm")
    return img.resize((size_px, size_px), Image.LANCZOS)


def main():
    icons = os.path.join(HERE, "icons")
    os.makedirs(icons, exist_ok=True)
    os.makedirs(os.path.join(HERE, "packaging"), exist_ok=True)
    big = draw(1024)
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(icons, "icon-512.png"))
    big.resize((192, 192), Image.LANCZOS).save(os.path.join(icons, "icon-192.png"))
    draw(512, maskable=True).save(os.path.join(icons, "maskable-512.png"))
    a = Image.new("RGBA", (180, 180), (20, 48, 120, 255))
    a.alpha_composite(big.resize((180, 180), Image.LANCZOS))
    a.convert("RGB").save(os.path.join(icons, "apple-touch-icon.png"))
    small = draw(1024, tag=False)                 # 小尺寸不放「資料助秘」字（太小看不清）
    small.resize((32, 32), Image.LANCZOS).save(os.path.join(icons, "favicon-32.png"))
    ico_big = [big.resize((s, s), Image.LANCZOS) for s in (256, 128, 64, 48)]
    ico_small = [small.resize((s, s), Image.LANCZOS) for s in (32, 24, 16)]
    ico_big[0].save(os.path.join(HERE, "packaging", "icon.ico"), sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
                    append_images=ico_big[1:] + ico_small)
    small.resize((48, 48), Image.LANCZOS).save(os.path.join(HERE, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    print("完成")


if __name__ == "__main__":
    main()
