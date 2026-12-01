"""Sinh cac bien the logo EduTrack Vision tu cung 1 hinh mat + mu tot nghiep.

Chay tu goc repo: python docs/brand/make_brand.py. SVG ghi vao docs/brand/; PNG cho app va web render bang trinh duyet
(xem docs/brand/README.md).
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent

DEFS = """  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#1E3A8A"/>
      <stop offset="1" stop-color="#0EA5E9"/>
    </linearGradient>
    <linearGradient id="iris" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#38BDF8"/>
      <stop offset="1" stop-color="#1D4ED8"/>
    </linearGradient>
  </defs>
"""


def mark(eye_stroke: str = "") -> str:
    """Mat + mu tot nghiep tren khung 1024; ``eye_stroke`` (mau) them vien cho nen sang."""
    stroke = f' stroke="{eye_stroke}" stroke-width="22" stroke-linejoin="round"' if eye_stroke else ""
    return f"""    <path d="M176 640 Q512 330 848 640 Q512 950 176 640 Z" fill="#FFFFFF"{stroke}/>
    <circle cx="512" cy="640" r="150" fill="url(#iris)"/>
    <circle cx="512" cy="640" r="68" fill="#0F172A"/>
    <circle cx="566" cy="588" r="30" fill="#FFFFFF"/>
    <path d="M340 372 L340 472 Q512 552 684 472 L684 372 Z" fill="#0F172A" stroke="#FFFFFF" stroke-width="12" stroke-linejoin="round"/>
    <polygon points="512,190 836,316 512,442 188,316" fill="#0F172A" stroke="#FFFFFF" stroke-width="12" stroke-linejoin="round"/>
    <polyline points="512,316 760,350 760,470" fill="none" stroke="#FBBF24" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="760" cy="492" r="24" fill="#FBBF24"/>
    <circle cx="512" cy="316" r="18" fill="#FBBF24"/>
"""


def svg(body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">\n'
        "  <title>EduTrack Vision</title>\n" + DEFS + body + "</svg>\n"
    )


VARIANTS = {
    # Huy hieu bo goc: web admin, favicon
    "edutrack-icon.svg": '  <rect width="1024" height="1024" rx="224" fill="url(#bg)"/>\n'
    + '  <g transform="translate(0 24)">\n' + mark() + "  </g>\n",
    # Vuong tran nen: nguon icon app (iOS, Android cu, web, Windows, macOS tu bo goc)
    "edutrack-icon-square.svg": '  <rect width="1024" height="1024" fill="url(#bg)"/>\n'
    + '  <g transform="translate(0 24)">\n' + mark() + "  </g>\n",
    # Adaptive icon Android: lop truoc trong vung an toan (duong kinh ~61%), lop nen la gradient
    "edutrack-icon-foreground.svg": '  <g transform="translate(512 512) scale(0.66) translate(-512 -488)">\n'
    + mark() + "  </g>\n",
    "edutrack-icon-background.svg": '  <rect width="1024" height="1024" fill="url(#bg)"/>\n',
    # Tren nen sang (man dang nhap app): mat vien navy
    "edutrack-mark.svg": '  <g transform="translate(0 24)">\n' + mark(eye_stroke="#1E3A8A") + "  </g>\n",
}

if __name__ == "__main__":
    for name, body in VARIANTS.items():
        (HERE / name).write_text(svg(body), encoding="utf-8")
        print("wrote", name)
