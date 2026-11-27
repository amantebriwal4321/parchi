"""Render the three demo images in web/samples. All names are made up."""
import random
from PIL import Image, ImageDraw, ImageFilter, ImageFont

G = "/usr/share/fonts/truetype/sand-box/google/"
def font(path, size):
    return ImageFont.truetype(G + path, size)

def paper(w, h, tint=(252, 249, 240)):
    im = Image.new("RGB", (w, h), tint)
    px = im.load()
    rnd = random.Random(7)
    for _ in range(w * h // 40):
        x, y = rnd.randrange(w), rnd.randrange(h)
        c = px[x, y]; d = rnd.randint(-6, 3)
        px[x, y] = (c[0] + d, c[1] + d, c[2] + d)
    return im

def prescription():
    im = paper(1200, 1600)
    d = ImageDraw.Draw(im)
    serif = font("Noto Serif/NotoSerif-VariableFont_wdth,wght.ttf", 46)
    small = font("Noto Sans/NotoSans-VariableFont_wdth,wght.ttf", 26)
    hand = font("Kalam/Kalam-Bold.ttf", 52)
    hand2 = font("Kalam/Kalam-Regular.ttf", 44)
    d.rectangle([0, 0, 1200, 190], fill=(16, 82, 120))
    d.text((60, 40), "Dr. Meera Iyer, MBBS, MD", font=serif, fill="white")
    d.text((60, 110), "Sanjeevani Clinic · 4th Cross, Malleshwaram, Bengaluru 560003", font=small, fill=(220, 235, 245))
    d.text((60, 230), "Name: ____________________     Age: ____     Date: 21/11/2026", font=small, fill=(90, 90, 90))
    d.text((210, 214), "Suresh K", font=hand2, fill=(20, 40, 120))
    d.text((488, 214), "58", font=hand2, fill=(20, 40, 120))
    d.text((60, 320), "Rx", font=font("Noto Serif/NotoSerif-VariableFont_wdth,wght.ttf", 80), fill=(16, 82, 120))
    ink = (18, 32, 110)
    lines = [
        "1. Tab Dolo 650   1-0-1   x 5 days",
        "2. Cap Pan D   1-0-0  before food  x 10 days",
        "3. Tab Augmentin 625   1-0-1   x 5 days",
        "4. Tab Telma 40   0-0-1   x 30 days",
        "5. Tab Glycomet GP 1   1-0-1  PC  x 30 days",
    ]
    y = 450
    rnd = random.Random(3)
    for ln in lines:
        d.text((90 + rnd.randint(-8, 8), y), ln, font=hand, fill=ink)
        y += 130
    d.text((90, y + 40), "Review after 1 month. Check sugar fasting.", font=hand2, fill=ink)
    d.text((780, 1440), "M. Iyer", font=font("Caveat Brush/CaveatBrush-Regular.ttf", 70), fill=ink)
    im = im.rotate(-1.2, resample=Image.BICUBIC, fillcolor=(235, 230, 220)).filter(ImageFilter.GaussianBlur(0.6))
    im.save("web/samples/prescription.jpg", quality=86)

def bill():
    im = paper(1100, 1500, (255, 255, 252))
    d = ImageDraw.Draw(im)
    mono = font("DM Mono/DMMono-Regular.ttf", 30) if False else ImageFont.truetype("/usr/share/fonts/truetype/sand-box/google/DM Mono/DMMono-Regular.ttf", 30)
    bold = ImageFont.truetype("/usr/share/fonts/truetype/sand-box/google/DM Mono/DMMono-Medium.ttf", 40)
    d.text((300, 50), "SRI VINAYAKA MEDICALS", font=bold, fill="black")
    d.text((230, 110), "12 Sampige Road, Bengaluru 560003", font=mono, fill="black")
    d.text((330, 155), "DL No KA-B12-20B-4471", font=mono, fill="black")
    d.text((60, 230), "Bill No 4471/26      Date 21-11-2026", font=mono, fill="black")
    d.line([60, 290, 1040, 290], fill="black", width=2)
    cols = [60, 600, 760, 900]
    for x, h in zip(cols, ["Item", "Qty", "Rate", "Amount"]):
        d.text((x, 305), h, font=mono, fill="black")
    d.line([60, 355, 1040, 355], fill="black", width=2)
    rows = [("Dolo 650 Tab", 10, 3.36), ("Pan D Cap", 10, 19.90), ("Augmentin 625 Tab", 10, 22.35),
            ("Telma 40 Tab", 30, 8.95), ("Glycomet GP 1 Tab", 60, 6.10)]
    y = 380
    total = 0
    for name, q, r in rows:
        amt = round(q * r, 2); total += amt
        d.text((cols[0], y), name, font=mono, fill="black")
        d.text((cols[1], y), str(q), font=mono, fill="black")
        d.text((cols[2], y), f"{r:.2f}", font=mono, fill="black")
        d.text((cols[3], y), f"{amt:.2f}", font=mono, fill="black")
        y += 70
    d.line([60, y + 10, 1040, y + 10], fill="black", width=2)
    d.text((560, y + 40), f"Grand Total  {total:.2f}", font=bold, fill="black")
    d.text((60, y + 140), "Get well soon. Goods once sold will not be taken back.", font=mono, fill="black")
    im = im.rotate(0.8, resample=Image.BICUBIC, fillcolor=(230, 228, 222)).filter(ImageFilter.GaussianBlur(0.5))
    im.save("web/samples/bill.jpg", quality=86)
    return total

def strip():
    im = Image.new("RGB", (1400, 900), (196, 200, 206))
    d = ImageDraw.Draw(im)
    for i in range(0, 1400, 6):
        d.line([i, 0, i, 900], fill=(188 + (i // 6) % 3 * 6, 192, 200))
    d.rounded_rectangle([60, 80, 1340, 820], radius=30, fill=(232, 236, 240), outline=(170, 175, 182), width=4)
    b = ImageFont.truetype(G + "Inter/Inter-VariableFont_opsz,wght.ttf", 120) if False else font("Noto Sans/NotoSans-VariableFont_wdth,wght.ttf", 120)
    m = font("Noto Sans/NotoSans-VariableFont_wdth,wght.ttf", 46)
    s = font("Noto Sans/NotoSans-VariableFont_wdth,wght.ttf", 36)
    d.rectangle([60, 120, 1340, 300], fill=(20, 90, 170))
    d.text((110, 140), "Telma 40", font=b, fill="white")
    d.text((110, 340), "Telmisartan Tablets IP 40 mg", font=m, fill=(20, 40, 80))
    d.text((110, 420), "15 Tablets", font=m, fill=(20, 40, 80))
    d.text((110, 520), "M.R.P. Rs. 134.25 incl. of all taxes", font=m, fill=(150, 20, 20))
    d.text((110, 610), "B.No. TL2611  Mfd 07/2026  Exp 06/2028", font=s, fill=(60, 60, 70))
    d.text((110, 680), "Schedule H prescription drug", font=s, fill=(60, 60, 70))
    im = im.filter(ImageFilter.GaussianBlur(0.7))
    im.save("web/samples/strip.jpg", quality=86)

if __name__ == "__main__":
    prescription(); print("bill total", bill()); strip()
