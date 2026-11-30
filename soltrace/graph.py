# -*- coding: utf-8 -*-
"""Layered flow diagram: columns of boxes, curved edges with labels.

One layout, two renderers: SVG (for README / browser) and a reportlab Drawing
(for the PDF report).
"""
import math
from xml.sax.saxutils import escape

BOX_W, BOX_H, COL_GAP, ROW_GAP, PAD = 190, 46, 120, 18, 20

KIND_COLORS = {
    "source": "#e8eef7",     # victim / origin
    "flagged": "#fbe3e1",    # attacker-controlled
    "wallet": "#fff4dc",     # unlabelled wallets
    "service": "#e4f3e8",    # DEX, lending, bridges, exchanges
    "mixer": "#ece4f5",
    "other": "#f0f0f0",
}


def layout(columns, edges, box_w=BOX_W, col_gap=COL_GAP):
    """columns: [[{id,title,subtitle,kind}], ...]; edges: [{src,dst,label,weight}]"""
    pos = {}
    max_rows = max(len(c) for c in columns)
    height = PAD * 2 + max_rows * BOX_H + (max_rows - 1) * ROW_GAP + 20
    width = PAD * 2 + len(columns) * box_w + (len(columns) - 1) * col_gap
    for ci, col in enumerate(columns):
        col_h = len(col) * BOX_H + (len(col) - 1) * ROW_GAP
        y0 = (height - col_h) / 2
        x = PAD + ci * (box_w + col_gap)
        for ri, n in enumerate(col):
            pos[n["id"]] = (x, y0 + ri * (BOX_H + ROW_GAP), n)
    wmax = max([e.get("weight", 1) for e in edges] or [1])
    lay_edges = []
    for e in edges:
        if e["src"] not in pos or e["dst"] not in pos:
            continue
        sx, sy, _ = pos[e["src"]]
        dx, dy, _ = pos[e["dst"]]
        w = 1 + 7 * math.sqrt(max(e.get("weight", 1), 0) / wmax) if wmax else 1
        if dx > sx:
            p0 = (sx + box_w, sy + BOX_H / 2)
            p1 = (dx, dy + BOX_H / 2)
        elif dx < sx:   # backwards edge (round trip): from left side to right side, drawn below
            p0 = (sx, sy + BOX_H * 0.8)
            p1 = (dx + box_w, dy + BOX_H * 0.8)
        else:           # same column
            p0 = (sx + box_w, sy + BOX_H * 0.7)
            p1 = (dx + box_w, dy + BOX_H * 0.3)
        lay_edges.append(dict(e, p0=p0, p1=p1, w=w))
    return width, height, pos, lay_edges


def _curve(p0, p1, same_col=False):
    (x0, y0), (x1, y1) = p0, p1
    if same_col:
        return (x0 + 60, y0), (x1 + 60, y1)
    dx = (x1 - x0) * 0.5
    return (x0 + dx, y0), (x1 - dx, y1)


def to_svg(columns, edges, title=None, note=None, box_w=BOX_W, col_gap=COL_GAP):
    width, height, pos, lay = layout(columns, edges, box_w, col_gap)
    top = 40 if title else 0
    bottom = 30 if note else 0
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
           'font-family="Helvetica, Arial, sans-serif">' % (width, height + top + bottom, width, height + top + bottom),
           '<rect width="100%" height="100%" fill="#ffffff"/>',
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
           'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#7a7a7a"/></marker></defs>']
    if title:
        out.append('<text x="%d" y="26" font-size="17" font-weight="bold" fill="#222">%s</text>' % (PAD, escape(title)))
    out.append('<g transform="translate(0,%d)">' % top)
    for e in lay:
        same = abs(e["p0"][0] - e["p1"][0]) < 1
        c1, c2 = _curve(e["p0"], e["p1"], same)
        col = e.get("color", "#9a9a9a")
        out.append('<path d="M%.1f,%.1f C%.1f,%.1f %.1f,%.1f %.1f,%.1f" fill="none" stroke="%s" '
                   'stroke-opacity="0.75" stroke-width="%.1f" marker-end="url(#arr)"/>' % (
                       e["p0"][0], e["p0"][1], c1[0], c1[1], c2[0], c2[1], e["p1"][0], e["p1"][1], col, e["w"]))
        if e.get("label"):
            mx = (e["p0"][0] + e["p1"][0]) / 2 + (60 if same else 0)
            my = (e["p0"][1] + e["p1"][1]) / 2 - 4
            out.append('<text x="%.1f" y="%.1f" font-size="10.5" text-anchor="middle" fill="#333" '
                       'paint-order="stroke" stroke="#fff" stroke-width="3">%s</text>' % (mx, my, escape(e["label"])))
    for nid, (x, y, n) in pos.items():
        fill = KIND_COLORS.get(n.get("kind"), KIND_COLORS["other"])
        out.append('<rect x="%.1f" y="%.1f" width="%d" height="%d" rx="6" fill="%s" stroke="#888"/>' % (x, y, box_w, BOX_H, fill))
        out.append('<text x="%.1f" y="%.1f" font-size="12" font-weight="bold" fill="#111">%s</text>' % (x + 8, y + 18, escape(n["title"])))
        if n.get("subtitle"):
            out.append('<text x="%.1f" y="%.1f" font-size="10.5" fill="#444">%s</text>' % (x + 8, y + 35, escape(n["subtitle"])))
    out.append('</g>')
    if note:
        out.append('<text x="%d" y="%d" font-size="10.5" fill="#555">%s</text>' % (PAD, height + top + 20, escape(note)))
    out.append('</svg>')
    return "\n".join(out)


def to_drawing(columns, edges, max_width, font="Helvetica", font_bold="Helvetica-Bold", box_w=BOX_W,
               col_gap=COL_GAP, title_size=12, sub_size=10.5):
    """reportlab Drawing scaled to max_width (points)."""
    from reportlab.graphics.shapes import Drawing, Group, Path, Polygon, Rect, String
    from reportlab.lib.colors import HexColor, white

    width, height, pos, lay = layout(columns, edges, box_w, col_gap)
    s = min(1.0, max_width / float(width))
    d = Drawing(width * s, height * s)
    g = Group()
    g.transform = (s, 0, 0, -s, 0, height * s)   # flip y: layout uses top-left origin

    for e in lay:
        same = abs(e["p0"][0] - e["p1"][0]) < 1
        c1, c2 = _curve(e["p0"], e["p1"], same)
        p = Path(strokeColor=HexColor(e.get("color", "#9a9a9a")), strokeWidth=e["w"], fillColor=None)
        p.moveTo(*e["p0"])
        p.curveTo(c1[0], c1[1], c2[0], c2[1], e["p1"][0], e["p1"][1])
        g.add(p)
        # arrow head
        ang = math.atan2(e["p1"][1] - c2[1], e["p1"][0] - c2[0])
        L, W = 9, 4.5
        tip = e["p1"]
        b1 = (tip[0] - L * math.cos(ang) + W * math.sin(ang), tip[1] - L * math.sin(ang) - W * math.cos(ang))
        b2 = (tip[0] - L * math.cos(ang) - W * math.sin(ang), tip[1] - L * math.sin(ang) + W * math.cos(ang))
        g.add(Polygon([tip[0], tip[1], b1[0], b1[1], b2[0], b2[1]], fillColor=HexColor("#7a7a7a"), strokeColor=None))
    for nid, (x, y, n) in pos.items():
        fill = KIND_COLORS.get(n.get("kind"), KIND_COLORS["other"])
        g.add(Rect(x, y, box_w, BOX_H, rx=6, ry=6, fillColor=HexColor(fill), strokeColor=HexColor("#888888")))
    d.add(g)
    # text is added unflipped, in drawing coordinates
    for e in lay:
        if not e.get("label"):
            continue
        same = abs(e["p0"][0] - e["p1"][0]) < 1
        mx = (e["p0"][0] + e["p1"][0]) / 2 + (60 if same else 0)
        my = (e["p0"][1] + e["p1"][1]) / 2 - 4
        tw = len(e["label"]) * sub_size * 0.55
        d.add(Rect((mx - tw / 2) * s, (height - my - 3) * s, tw * s, (sub_size + 2.5) * s, fillColor=white, strokeColor=None))
        d.add(String(mx * s, (height - my) * s, e["label"], fontName=font, fontSize=sub_size * s,
                     textAnchor="middle", fillColor=HexColor("#333333")))
    for nid, (x, y, n) in pos.items():
        d.add(String((x + 7) * s, (height - y - 19) * s, n["title"], fontName=font_bold, fontSize=title_size * s,
                     fillColor=HexColor("#111111")))
        if n.get("subtitle"):
            d.add(String((x + 7) * s, (height - y - 37) * s, n["subtitle"], fontName=font, fontSize=sub_size * s,
                         fillColor=HexColor("#444444")))
    return d
