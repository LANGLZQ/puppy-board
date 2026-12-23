"""小狗白板核心：元素模型、无限画布视图、图片/便签增强、SVG/PNG/Markdown 导出、文本查找。

纯标准库。元素坐标始终是画布坐标；Viewport 只做屏幕<->画布换算，
缩放/平移不改动任何元素坐标（v1 JSON 无 viewport 字段也能打开）。
"""
import base64, copy, html, json, math, mimetypes, os, struct, zlib

COLORS = ["#111827", "#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6"]
STICKY_COLORS = ["#fef08a", "#bbf7d0", "#bfdbfe", "#fbcfe8", "#fed7aa"]
STICKY_GROUPS = {"想法": "#fef08a", "待办": "#bfdbfe", "进行中": "#fed7aa",
                 "风险": "#fecaca", "完成": "#bbf7d0", "疑问": "#fbcfe8"}


class Viewport:
    """无限画布视图：screen = canvas * zoom + offset。"""
    MIN_ZOOM, MAX_ZOOM = 0.1, 5.0

    def __init__(self, zoom=1.0, offset_x=0.0, offset_y=0.0):
        self.zoom = min(self.MAX_ZOOM, max(self.MIN_ZOOM, float(zoom)))
        self.offset_x = float(offset_x); self.offset_y = float(offset_y)

    def canvas_to_screen(self, x, y):
        return (x * self.zoom + self.offset_x, y * self.zoom + self.offset_y)

    def screen_to_canvas(self, x, y):
        return ((x - self.offset_x) / self.zoom, (y - self.offset_y) / self.zoom)

    def pan(self, dx_screen, dy_screen):
        self.offset_x += dx_screen; self.offset_y += dy_screen; return self

    def zoom_at(self, screen_x, screen_y, factor):
        cx, cy = self.screen_to_canvas(screen_x, screen_y)
        self.zoom = min(self.MAX_ZOOM, max(self.MIN_ZOOM, self.zoom * factor))
        self.offset_x = screen_x - cx * self.zoom
        self.offset_y = screen_y - cy * self.zoom
        return self

    def center_on(self, canvas_x, canvas_y, screen_w, screen_h):
        self.offset_x = screen_w / 2 - canvas_x * self.zoom
        self.offset_y = screen_h / 2 - canvas_y * self.zoom
        return self

    def zoom_to_fit(self, bounds, screen_w, screen_h, padding=40):
        """适应全板：把 bounds=(minx,miny,maxx,maxy) 完整装进屏幕并居中。空/退化范围重置。"""
        if not bounds or screen_w <= 0 or screen_h <= 0:
            return self.reset()
        minx, miny, maxx, maxy = bounds
        w, h = max(maxx - minx, 1.0), max(maxy - miny, 1.0)
        avail_w, avail_h = max(screen_w - 2 * padding, 10), max(screen_h - 2 * padding, 10)
        self.zoom = min(self.MAX_ZOOM, max(self.MIN_ZOOM, min(avail_w / w, avail_h / h)))
        self.center_on((minx + maxx) / 2, (miny + maxy) / 2, screen_w, screen_h)
        return self

    def reset(self):
        self.zoom, self.offset_x, self.offset_y = 1.0, 0.0, 0.0; return self

    def to_dict(self):
        return {"zoom": self.zoom, "offset_x": self.offset_x, "offset_y": self.offset_y}

    @classmethod
    def from_dict(cls, d):
        d = d or {}
        return cls(d.get("zoom", 1.0), d.get("offset_x", 0.0), d.get("offset_y", 0.0))


def element_center(e):
    t = e["type"]
    if t == "pen":
        pts = e["points"] or [[0, 0]]
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    if t == "arrow":
        return ((e["x1"] + e["x2"]) / 2, (e["y1"] + e["y2"]) / 2)
    if t == "text":
        return (e["x"], e["y"])
    return (e["x"] + e.get("w", 0) / 2, e["y"] + e.get("h", 0) / 2)


def element_bounds(e):
    t = e["type"]
    if t == "pen":
        pts = e["points"] or [[0, 0]]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)
    if t == "arrow":
        return min(e["x1"], e["x2"]), min(e["y1"], e["y2"]), max(e["x1"], e["x2"]), max(e["y1"], e["y2"])
    if t == "text":
        return e["x"], e["y"] - e.get("size", 18), e["x"] + len(str(e.get("text", ""))) * e.get("size", 18) * 0.7, e["y"] + 4
    return e["x"], e["y"], e["x"] + e.get("w", 0), e["y"] + e.get("h", 0)


class Board:
    def __init__(self, title="未命名白板", width=1200, height=800):
        self.title = title; self.width = width; self.height = height; self.elements = []
        self.viewport = Viewport()
        self._undo = []; self._redo = []; self._seq = 0

    UNDO_LIMIT = 100
    def _snap(self):
        self._undo.append(copy.deepcopy(self.elements))
        if len(self._undo) > self.UNDO_LIMIT: del self._undo[:len(self._undo) - self.UNDO_LIMIT]
        self._redo.clear()
    def push_undo(self):
        """GUI 拖拽开始时调用：整段拖拽只占一步撤销。"""
        self._snap()
    def _add(self, el):
        self._snap(); self._seq += 1; el["id"] = self._seq; self.elements.append(el); return el
    def get(self, el_id):
        return next((e for e in self.elements if e["id"] == el_id), None)

    def add_pen(self, points, color="#111827", width=3):
        return self._add({"type": "pen", "points": [list(p) for p in points], "color": color, "width": width})
    def add_shape(self, kind, x, y, w, h, text="", color="#3b82f6", fill="none"):
        if kind not in ("rect", "ellipse", "diamond"): raise ValueError(kind)
        return self._add({"type": kind, "x": x, "y": y, "w": w, "h": h, "text": text, "color": color, "fill": fill})
    def add_text(self, x, y, text, color="#111827", size=18):
        return self._add({"type": "text", "x": x, "y": y, "text": text, "color": color, "size": size})
    def add_sticky(self, x, y, text, color="#fef08a", group="", owner="", votes=0):
        if group in STICKY_GROUPS: color = STICKY_GROUPS[group]
        return self._add({"type": "sticky", "x": x, "y": y, "w": 160, "h": 120, "text": text,
                          "color": color, "group": group, "owner": owner, "votes": int(votes)})
    def add_arrow(self, x1, y1, x2, y2, color="#111827", text=""):
        return self._add({"type": "arrow", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "text": text})
    def add_image(self, x, y, path, w=240, h=180, alt=""):
        path = str(path)
        return self._add({"type": "image", "x": x, "y": y, "w": w, "h": h, "path": path,
                          "alt": alt or os.path.basename(path), "missing": not os.path.isfile(path)})

    def vote_sticky(self, el_id, delta=1):
        e = self.get(el_id)
        if not e or e["type"] != "sticky": return None
        self._snap(); e["votes"] = max(0, int(e.get("votes", 0)) + int(delta)); return e["votes"]
    def set_sticky_meta(self, el_id, group=None, owner=None):
        e = self.get(el_id)
        if not e or e["type"] != "sticky": return False
        self._snap()
        if group is not None:
            e["group"] = group
            if group in STICKY_GROUPS: e["color"] = STICKY_GROUPS[group]
        if owner is not None: e["owner"] = owner
        return True
    def sticky_ranking(self):
        return sorted((e for e in self.elements if e["type"] == "sticky"),
                      key=lambda e: (-int(e.get("votes", 0)), e["id"]))

    def refresh_images(self):
        missing = []
        for e in self.elements:
            if e["type"] == "image":
                e["missing"] = not os.path.isfile(e.get("path", ""))
                if e["missing"]: missing.append(e["path"])
        return missing

    def search_text(self, query, case_sensitive=False):
        q = str(query or "").strip()
        if not q: return []
        needle = q if case_sensitive else q.lower()
        out = []
        for e in self.elements:
            texts = [str(e.get("text", "")), str(e.get("alt", "")), str(e.get("owner", "")),
                     str(e.get("group", "")), os.path.basename(str(e.get("path", "")))]
            hay = " ".join(texts)
            if needle in (hay if case_sensitive else hay.lower()):
                out.append({"id": e["id"], "type": e["type"],
                            "text": str(e.get("text") or e.get("alt") or ""),
                            "center": element_center(e)})
        return out

    # ---- v1.2 选择与排版（学 Excalidraw/tldraw/Miro/Whimsical 的选择模型，自写实现）----
    @staticmethod
    def _locked(e): return bool(e.get("locked"))
    def board_bounds(self):
        if not self.elements: return None
        bs = [element_bounds(e) for e in self.elements]
        return (min(b[0] for b in bs), min(b[1] for b in bs),
                max(b[2] for b in bs), max(b[3] for b in bs))
    def zoom_to_fit(self, screen_w=1100, screen_h=560, padding=40):
        self.viewport.zoom_to_fit(self.board_bounds(), screen_w, screen_h, padding)
        return self.viewport
    def hit_test(self, x, y):
        """返回最上层命中元素 id（锁定元素也返回，供 GUI 点选解锁；框选则排除锁定）。"""
        for e in reversed(self.elements):
            x0, y0, x1, y1 = element_bounds(e)
            if x0 - 4 <= x <= x1 + 4 and y0 - 4 <= y <= y1 + 4: return e["id"]
        return None
    def select_in_rect(self, x0, y0, x1, y1, mode="intersect"):
        """框选：intersect=包围盒相交即选，contain=完全包含才选；锁定元素排除（同 Excalidraw）。"""
        if mode not in ("intersect", "contain"): raise ValueError(mode)
        rx0, rx1 = min(x0, x1), max(x0, x1); ry0, ry1 = min(y0, y1), max(y0, y1)
        out = []
        for e in self.elements:
            if self._locked(e): continue
            ex0, ey0, ex1, ey1 = element_bounds(e)
            hit = (ex0 >= rx0 and ey0 >= ry0 and ex1 <= rx1 and ey1 <= ry1) if mode == "contain" \
                else (ex0 <= rx1 and ex1 >= rx0 and ey0 <= ry1 and ey1 >= ry0)
            if hit: out.append(e["id"])
        return out
    def _translate(self, e, dx, dy):
        if e["type"] == "pen": e["points"] = [[x + dx, y + dy] for x, y in e["points"]]
        elif e["type"] == "arrow": e["x1"] += dx; e["y1"] += dy; e["x2"] += dx; e["y2"] += dy
        else: e["x"] += dx; e["y"] += dy
    def translate(self, ids, dx, dy):
        """无撤销快照的批量平移（GUI 拖拽中逐帧调用，拖拽前先 push_undo）；跳过锁定。"""
        idset = set(ids); n = 0
        for e in self.elements:
            if e["id"] in idset and not self._locked(e):
                self._translate(e, dx, dy); n += 1
        return n
    def move_many(self, ids, dx, dy):
        ids = [i for i in ids if self.get(i) and not self._locked(self.get(i))]
        if not ids: return 0
        self._snap(); return self.translate(ids, dx, dy)
    def delete_many(self, ids):
        idset = {i for i in ids if self.get(i) and not self._locked(self.get(i))}
        if not idset: return 0
        self._snap(); before = len(self.elements)
        self.elements = [e for e in self.elements if e["id"] not in idset]
        return before - len(self.elements)
    def duplicate(self, ids, dx=24, dy=24):
        """复制选中元素（偏移、新 id、一步撤销）；锁定元素不复制。返回新 id 列表。"""
        src = [self.get(i) for i in ids]
        src = [e for e in src if e and not self._locked(e)]
        if not src: return []
        self._snap(); new_ids = []
        for e in src:
            c = copy.deepcopy(e); self._seq += 1; c["id"] = self._seq
            c.pop("locked", None); self._translate(c, dx, dy)
            self.elements.append(c); new_ids.append(c["id"])
        return new_ids
    def set_locked(self, ids, locked=True):
        targets = [self.get(i) for i in ids]; targets = [e for e in targets if e]
        if not targets: return 0
        self._snap()
        for e in targets: e["locked"] = bool(locked)
        return len(targets)
    def align(self, ids, mode):
        """对齐（≥2 个未锁定）：left/right/top/bottom/center-h/center-v/center，
        以选区最外缘/中心为参照（同 Whimsical/Miro）。一步撤销，返回实际移动数。"""
        if mode not in ("left", "right", "top", "bottom", "center-h", "center-v", "center"):
            raise ValueError(mode)
        els = [self.get(i) for i in ids]
        els = [e for e in els if e and not self._locked(e)]
        if len(els) < 2: return 0
        bs = {e["id"]: element_bounds(e) for e in els}
        minx = min(b[0] for b in bs.values()); maxx = max(b[2] for b in bs.values())
        miny = min(b[1] for b in bs.values()); maxy = max(b[3] for b in bs.values())
        self._snap()
        for e in els:
            x0, y0, x1, y1 = bs[e["id"]]; dx = dy = 0.0
            if mode in ("left", "center"): dx = minx - x0 if mode == "left" else (minx + maxx) / 2 - (x0 + x1) / 2
            if mode == "right": dx = maxx - x1
            if mode == "center-h": dx = (minx + maxx) / 2 - (x0 + x1) / 2
            if mode in ("top", "center"): dy = miny - y0 if mode == "top" else (miny + maxy) / 2 - (y0 + y1) / 2
            if mode == "bottom": dy = maxy - y1
            if mode == "center-v": dy = (miny + maxy) / 2 - (y0 + y1) / 2
            self._translate(e, dx, dy)
        return len(els)
    def distribute(self, ids, axis="h"):
        """分布（≥3 个未锁定）：沿 h/v 把元素中心在两端极值之间等距排开。"""
        if axis not in ("h", "v"): raise ValueError(axis)
        els = [self.get(i) for i in ids]
        els = [e for e in els if e and not self._locked(e)]
        if len(els) < 3: return 0
        idx = 0 if axis == "h" else 1
        els.sort(key=lambda e: element_center(e)[idx])
        centers = [element_center(e)[idx] for e in els]
        lo, hi = centers[0], centers[-1]
        if hi == lo: return 0
        self._snap()
        for i, e in enumerate(els):
            target = lo + (hi - lo) * i / (len(els) - 1)
            d = target - centers[i]
            self._translate(e, d if axis == "h" else 0, 0 if axis == "h" else d)
        return len(els)
    def reorder(self, ids, action):
        """图层顺序：front/back/forward/backward。elements 顺序即绘制顺序（后=上层）。"""
        if action not in ("front", "back", "forward", "backward"): raise ValueError(action)
        idset = {i for i in ids if self.get(i)}
        if not idset: return 0
        self._snap()
        if action in ("front", "back"):
            picked = [e for e in self.elements if e["id"] in idset]
            rest = [e for e in self.elements if e["id"] not in idset]
            self.elements = rest + picked if action == "front" else picked + rest
        else:
            step = 1 if action == "forward" else -1
            order = list(range(len(self.elements)))
            rng = range(len(order) - 2, -1, -1) if step > 0 else range(1, len(order))
            for i in rng:
                j = i + step
                if self.elements[i]["id"] in idset and self.elements[j]["id"] not in idset:
                    self.elements[i], self.elements[j] = self.elements[j], self.elements[i]
        return len(idset)

    def delete(self, el_id):
        e = self.get(el_id)
        if not e or self._locked(e): return False
        return self.delete_many([el_id]) == 1
    def move(self, el_id, dx, dy):
        e = self.get(el_id)
        if not e or self._locked(e): return False
        return self.move_many([el_id], dx, dy) == 1
    def undo(self):
        if not self._undo: return False
        self._redo.append(copy.deepcopy(self.elements)); self.elements = self._undo.pop(); return True
    def redo(self):
        if not self._redo: return False
        self._undo.append(copy.deepcopy(self.elements)); self.elements = self._redo.pop(); return True
    def clear(self): self._snap(); self.elements = []

    def to_dict(self):
        return {"title": self.title, "width": self.width, "height": self.height,
                "viewport": self.viewport.to_dict(), "elements": self.elements}
    @classmethod
    def from_dict(cls, d):
        b = cls(d.get("title", "白板"), d.get("width", 1200), d.get("height", 800))
        b.elements = d.get("elements", [])
        b.viewport = Viewport.from_dict(d.get("viewport"))
        b._seq = max([e.get("id", 0) for e in b.elements], default=0)
        b.refresh_images()
        return b
    def save(self, path):
        with open(path, "w", encoding="utf-8") as f: json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)
    @classmethod
    def load(cls, path):
        with open(path, encoding="utf-8") as f: return cls.from_dict(json.load(f))

    def export_svg(self, embed_images=False):
        self.refresh_images()
        embedded = 0
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" viewBox="0 0 {self.width} {self.height}">',
               f'<rect width="100%" height="100%" fill="white"/><title>{html.escape(self.title)}</title>',
               '<defs><marker id="arr" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L8,3 L0,6" fill="none" stroke="#111827"/></marker></defs>']
        for e in self.elements:
            t = e["type"]
            if t == "pen":
                pts = " ".join(f"{x},{y}" for x, y in e["points"])
                out.append(f'<polyline points="{pts}" fill="none" stroke="{e["color"]}" stroke-width="{e.get("width",3)}" stroke-linecap="round"/>')
            elif t == "rect":
                out.append(f'<rect x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" fill="{e.get("fill","none")}" stroke="{e["color"]}" stroke-width="2" rx="6"/>')
                if e.get("text"): out.append(self._text(e["x"]+e["w"]/2, e["y"]+e["h"]/2, e["text"], "middle"))
            elif t == "ellipse":
                out.append(f'<ellipse cx="{e["x"]+e["w"]/2}" cy="{e["y"]+e["h"]/2}" rx="{e["w"]/2}" ry="{e["h"]/2}" fill="{e.get("fill","none")}" stroke="{e["color"]}" stroke-width="2"/>')
                if e.get("text"): out.append(self._text(e["x"]+e["w"]/2, e["y"]+e["h"]/2, e["text"], "middle"))
            elif t == "diamond":
                cx, cy = e["x"]+e["w"]/2, e["y"]+e["h"]/2
                out.append(f'<polygon points="{cx},{e["y"]} {e["x"]+e["w"]},{cy} {cx},{e["y"]+e["h"]} {e["x"]},{cy}" fill="{e.get("fill","none")}" stroke="{e["color"]}" stroke-width="2"/>')
                if e.get("text"): out.append(self._text(cx, cy, e["text"], "middle"))
            elif t == "text": out.append(self._text(e["x"], e["y"], e["text"], "start", e.get("size", 18), e["color"]))
            elif t == "sticky":
                out.append(f'<rect x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" fill="{e["color"]}" stroke="#d1d5db" rx="4"/>')
                for i, line in enumerate(str(e["text"]).split("\n")):
                    out.append(self._text(e["x"]+10, e["y"]+28+i*20, line, "start", 15))
                meta = []
                if e.get("group"): meta.append(str(e["group"]))
                if e.get("owner"): meta.append("@" + str(e["owner"]))
                if e.get("votes"): meta.append(f'👍{e["votes"]}')
                if meta: out.append(self._text(e["x"]+10, e["y"]+e["h"]-10, " ".join(meta), "start", 12, "#374151"))
            elif t == "arrow":
                out.append(f'<line x1="{e["x1"]}" y1="{e["y1"]}" x2="{e["x2"]}" y2="{e["y2"]}" stroke="{e["color"]}" stroke-width="2" marker-end="url(#arr)"/>')
                if e.get("text"): out.append(self._text((e["x1"]+e["x2"])/2, (e["y1"]+e["y2"])/2-6, e["text"], "middle", 14))
            elif t == "image":
                if e.get("missing"):
                    out.append(f'<rect x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" fill="#f3f4f6" stroke="#ef4444" stroke-dasharray="6 4"/>')
                    out.append(self._text(e["x"]+10, e["y"]+24, "图片缺失: " + os.path.basename(e["path"]), "start", 14, "#ef4444"))
                else:
                    if embed_images:
                        with open(e["path"], "rb") as _f: raw = _f.read()
                        embedded += len(raw)
                        mime = mimetypes.guess_type(e["path"])[0] or "application/octet-stream"
                        href = f"data:{mime};base64," + base64.b64encode(raw).decode()
                    else:
                        href = e["path"]
                    out.append(f'<image x="{e["x"]}" y="{e["y"]}" width="{e["w"]}" height="{e["h"]}" href="{html.escape(href, quote=True)}"><title>{html.escape(str(e.get("alt","")))}</title></image>')
        if embedded:
            out.insert(1, f'<!-- embedded image bytes: {embedded} (base64 内嵌会让 SVG 变大) -->')
        out.append("</svg>"); return "\n".join(out)

    @staticmethod
    def _text(x, y, text, anchor="start", size=16, color="#111827"):
        return f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-family="sans-serif">{html.escape(str(text))}</text>'

    def export_markdown(self):
        self.refresh_images()
        lines = [f"# {self.title}", ""]
        stickies = self.sticky_ranking()
        if stickies:
            lines.append("## 便签（按投票排序）")
            groups = {}
            for e in stickies: groups.setdefault(e.get("group") or "未分组", []).append(e)
            for g in sorted(groups, key=lambda g: (g == "未分组", g)):
                lines.append(f"### {g}")
                for e in groups[g]:
                    meta = []
                    if e.get("votes"): meta.append(f"👍{e['votes']}")
                    if e.get("owner"): meta.append("@" + str(e["owner"]))
                    suffix = ("（" + " ".join(meta) + "）") if meta else ""
                    lines.append(f"- {str(e['text']).replace(chr(10), ' / ')}{suffix}")
            lines.append("")
        others = [e for e in self.elements if e["type"] in ("text", "rect", "ellipse", "diamond") and e.get("text")]
        if others:
            lines.append("## 文本与形状")
            for e in others: lines.append(f"- [{e['type']}] {e['text']}")
            lines.append("")
        images = [e for e in self.elements if e["type"] == "image"]
        if images:
            lines.append("## 图片")
            for e in images:
                note = "（⚠️ 文件缺失）" if e.get("missing") else ""
                lines.append(f"- ![{e.get('alt','')}]({e['path']}){note}")
            lines.append("")
        arrows = [e for e in self.elements if e["type"] == "arrow" and e.get("text")]
        if arrows:
            lines.append("## 连线")
            for e in arrows: lines.append(f"- {e['text']}")
            lines.append("")
        lines.append(f"<!-- 共 {len(self.elements)} 个元素，由小狗白板导出 -->")
        return "\n".join(lines) + "\n"

    def export_png(self, scale=1.0):
        """纯标准库光栅化。诚实标注：无字体库，文本画占位横条、图片画占位框；
        要看文字请用 SVG/Markdown。范围按元素包围盒（含负坐标）。"""
        return _render_png(self, scale)


def _hex_rgb(c, default=(17, 24, 39)):
    try:
        c = str(c).lstrip("#")
        if len(c) == 6: return tuple(int(c[i:i+2], 16) for i in (0, 2, 4))
    except Exception: pass
    return default


def _render_png(board, scale=1.0):
    board.refresh_images()
    if board.elements:
        bs = [element_bounds(e) for e in board.elements]
        minx = min(b[0] for b in bs) - 20; miny = min(b[1] for b in bs) - 20
        maxx = max(b[2] for b in bs) + 20; maxy = max(b[3] for b in bs) + 20
    else:
        minx, miny, maxx, maxy = 0, 0, board.width, board.height
    scale = max(0.1, min(4.0, float(scale)))
    W = max(1, min(4000, int((maxx - minx) * scale)))
    H = max(1, min(4000, int((maxy - miny) * scale)))
    px = bytearray(b"\xff\xff\xff" * W * H)

    def put(x, y, rgb):
        x, y = int(x), int(y)
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3; px[i:i+3] = bytes(rgb)
    def X(v): return (v - minx) * scale
    def Y(v): return (v - miny) * scale
    def fill_rect(x, y, w, h, rgb):
        for yy in range(max(0, int(Y(y))), min(H, int(Y(y + h)))):
            for xx in range(max(0, int(X(x))), min(W, int(X(x + w)))):
                put(xx, yy, rgb)
    def line(x1, y1, x2, y2, rgb, thick=2):
        steps = max(1, int(max(abs(X(x2)-X(x1)), abs(Y(y2)-Y(y1))) * 2))
        r = max(0, int(thick * scale / 2))
        for i in range(steps + 1):
            cx, cy = X(x1) + (X(x2)-X(x1)) * i / steps, Y(y1) + (Y(y2)-Y(y1)) * i / steps
            for dy in range(-r, r + 1):
                for dx in range(-r, r + 1): put(cx + dx, cy + dy, rgb)
    def rect_outline(x, y, w, h, rgb, thick=2):
        line(x, y, x+w, y, rgb, thick); line(x+w, y, x+w, y+h, rgb, thick)
        line(x+w, y+h, x, y+h, rgb, thick); line(x, y+h, x, y, rgb, thick)
    def ellipse(x, y, w, h, fill, stroke):
        cx, cy, rx, ry = x+w/2, y+h/2, max(w/2, 1), max(h/2, 1)
        for yy in range(max(0, int(Y(y))), min(H, int(Y(y+h)))):
            for xx in range(max(0, int(X(x))), min(W, int(X(x+w)))):
                vx, vy = (xx/scale+minx-cx)/rx, (yy/scale+miny-cy)/ry
                d = vx*vx + vy*vy
                if d <= 1.0:
                    if fill: put(xx, yy, fill)
                    if d > 0.92: put(xx, yy, stroke)
    def polygon(pts, fill, stroke):
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        for yy in range(max(0, int(Y(min(ys)))), min(H, int(Y(max(ys))))):
            cy = yy/scale + miny
            nodes = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
                if (y1 <= cy < y2) or (y2 <= cy < y1):
                    nodes.append(x1 + (cy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            if fill:
                for a, b in zip(nodes[::2], nodes[1::2]):
                    for xx in range(max(0, int(X(a))), min(W, int(X(b)))): put(xx, yy, fill)
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]): line(x1, y1, x2, y2, stroke, 2)
    def text_bar(x, y, text, size=16, rgb=(55, 65, 81)):
        for i, ln in enumerate(str(text).split("\n")):
            if not ln: continue
            w = max(8, len(ln) * size * 0.62)
            fill_rect(x, y + i * (size + 4), w, max(3, size * 0.45), rgb)

    for e in board.elements:
        t = e["type"]
        if t == "pen":
            rgb = _hex_rgb(e.get("color"))
            for a, b in zip(e["points"], e["points"][1:]): line(a[0], a[1], b[0], b[1], rgb, e.get("width", 3))
        elif t == "rect":
            if e.get("fill") not in (None, "none"): fill_rect(e["x"], e["y"], e["w"], e["h"], _hex_rgb(e["fill"]))
            rect_outline(e["x"], e["y"], e["w"], e["h"], _hex_rgb(e.get("color")))
            if e.get("text"): text_bar(e["x"]+10, e["y"]+e["h"]/2-8, e["text"])
        elif t == "ellipse":
            fill = None if e.get("fill") in (None, "none") else _hex_rgb(e["fill"])
            ellipse(e["x"], e["y"], e["w"], e["h"], fill, _hex_rgb(e.get("color")))
            if e.get("text"): text_bar(e["x"]+e["w"]/2-30, e["y"]+e["h"]/2-8, e["text"])
        elif t == "diamond":
            cx, cy = e["x"]+e["w"]/2, e["y"]+e["h"]/2
            fill = None if e.get("fill") in (None, "none") else _hex_rgb(e["fill"])
            polygon([(cx, e["y"]), (e["x"]+e["w"], cy), (cx, e["y"]+e["h"]), (e["x"], cy)], fill, _hex_rgb(e.get("color")))
            if e.get("text"): text_bar(cx-30, cy-8, e["text"])
        elif t == "sticky":
            fill_rect(e["x"], e["y"], e["w"], e["h"], _hex_rgb(e.get("color"), (254, 240, 138)))
            rect_outline(e["x"], e["y"], e["w"], e["h"], (209, 213, 219), 1)
            text_bar(e["x"]+10, e["y"]+14, e.get("text", ""), 15)
            for i in range(min(int(e.get("votes", 0)), 12)):
                fill_rect(e["x"]+10+i*14, e["y"]+e["h"]-16, 8, 8, (239, 68, 68))
        elif t == "text":
            text_bar(e["x"], e["y"]-e.get("size", 18), e.get("text", ""), e.get("size", 18), _hex_rgb(e.get("color")))
        elif t == "arrow":
            rgb = _hex_rgb(e.get("color")); line(e["x1"], e["y1"], e["x2"], e["y2"], rgb, 2)
            ang = math.atan2(e["y2"]-e["y1"], e["x2"]-e["x1"])
            for da in (2.6, -2.6):
                line(e["x2"], e["y2"], e["x2"]+14*math.cos(ang+da), e["y2"]+14*math.sin(ang+da), rgb, 2)
        elif t == "image":
            fill_rect(e["x"], e["y"], e["w"], e["h"], (243, 244, 246))
            rect_outline(e["x"], e["y"], e["w"], e["h"], (239, 68, 68) if e.get("missing") else (59, 130, 246), 2)
            line(e["x"], e["y"], e["x"]+e["w"], e["y"]+e["h"], (156, 163, 175), 1)
            line(e["x"]+e["w"], e["y"], e["x"], e["y"]+e["h"], (156, 163, 175), 1)

    raw = b"".join(b"\x00" + bytes(px[y*W*3:(y+1)*W*3]) for y in range(H))
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def template(name):
    b = Board({"brainstorm": "头脑风暴", "kanban": "看板", "flowchart": "流程图",
               "swot": "SWOT 分析", "retro": "复盘"}.get(name, name))
    if name == "brainstorm":
        b.add_shape("ellipse", 500, 320, 200, 100, "核心主题", fill="#dbeafe")
        for i, (x, y, t) in enumerate([(150, 120, "想法一"), (850, 120, "想法二"), (150, 550, "想法三"), (850, 550, "想法四")]):
            b.add_sticky(x, y, t, group="想法"); b.add_arrow(x+80, y+60, 600, 370)
    elif name == "kanban":
        for i, (col, grp) in enumerate([("待办", "待办"), ("进行中", "进行中"), ("已完成", "完成")]):
            b.add_shape("rect", 60+i*380, 60, 340, 640, "", color="#9ca3af"); b.add_text(80+i*380, 100, col, size=22)
            b.add_sticky(90+i*380, 140, f"{col}示例卡片", group=grp, owner="负责人")
    elif name == "flowchart":
        b.add_shape("ellipse", 500, 60, 200, 80, "开始", fill="#bbf7d0"); b.add_arrow(600, 140, 600, 190)
        b.add_shape("rect", 480, 190, 240, 90, "处理步骤"); b.add_arrow(600, 280, 600, 330)
        b.add_shape("diamond", 480, 330, 240, 120, "判断？"); b.add_arrow(600, 450, 600, 500)
        b.add_shape("ellipse", 500, 500, 200, 80, "结束", fill="#fbcfe8")
    elif name == "swot":
        for i, (x, y, t, c) in enumerate([(60, 60, "优势 S", "#bbf7d0"), (620, 60, "劣势 W", "#fecaca"),
                                          (60, 400, "机会 O", "#bfdbfe"), (620, 400, "威胁 T", "#fed7aa")]):
            b.add_shape("rect", x, y, 520, 300, "", color="#9ca3af", fill=c); b.add_text(x+20, y+40, t, size=22)
            b.add_sticky(x+20, y+70, t.split()[0] + "要点", group="想法")
    elif name == "retro":
        for i, (col, grp) in enumerate([("做得好", "完成"), ("待改进", "风险"), ("行动项", "待办")]):
            b.add_text(80+i*380, 90, col, size=22)
            b.add_sticky(80+i*380, 120, "写在这里", group=grp, owner="负责人", votes=0)
    else: raise ValueError(f"未知模板: {name}（可选 brainstorm/kanban/flowchart/swot/retro）")
    b._undo.clear(); b._redo.clear(); return b

TEMPLATES = ["brainstorm", "kanban", "flowchart", "swot", "retro"]
