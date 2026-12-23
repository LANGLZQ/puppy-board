import argparse, os, sys
from . import core

def _write_board(b, out, fmt=None, embed=False):
    fmt = (fmt or os.path.splitext(out)[1].lstrip(".") or "svg").lower()
    if fmt == "md": fmt = "markdown"
    missing = b.refresh_images()
    for p in missing: print("警告: 图片缺失:", p, file=sys.stderr)
    if fmt == "svg":
        data = b.export_svg(embed_images=embed)
        open(out, "w", encoding="utf-8").write(data)
        note = "（含 base64 内嵌图片，体积已标注在文件注释）" if embed else ""
        print(f"SVG 已导出 {out} {len(data.encode())} 字节{note}")
    elif fmt == "png":
        data = b.export_png()
        open(out, "wb").write(data)
        print(f"PNG 已导出 {out} {len(data)} 字节（文本为占位横条，见 README）")
    elif fmt == "markdown":
        data = b.export_markdown()
        open(out, "w", encoding="utf-8").write(data)
        print(f"Markdown 已导出 {out} {len(data.encode())} 字节")
    elif fmt == "json":
        b.save(out); print("JSON 已保存", out)
    else:
        raise ValueError(f"未知格式: {fmt}（可选 svg/png/markdown/json）")

def main(argv=None):
    ap = argparse.ArgumentParser(prog="puppy-board", description="小狗白板 v1.2.0")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("templates", help="列出模板")
    p = sub.add_parser("template", help="由模板导出"); p.add_argument("name")
    p.add_argument("-o", "--out", default="board.svg"); p.add_argument("--json")
    p.add_argument("--format", choices=["svg", "png", "markdown", "md", "json"])
    p.add_argument("--embed-images", action="store_true", help="SVG 内嵌图片 base64")
    p = sub.add_parser("export", help="导出已有 JSON 白板"); p.add_argument("file")
    p.add_argument("-o", "--out", default="board.svg")
    p.add_argument("--format", choices=["svg", "png", "markdown", "md", "json"])
    p.add_argument("--embed-images", action="store_true")
    p = sub.add_parser("search", help="按文本查找元素并定位"); p.add_argument("file"); p.add_argument("query")
    p = sub.add_parser("add-image", help="给白板 JSON 插入图片元素")
    p.add_argument("file"); p.add_argument("image")
    p.add_argument("--x", type=float, default=100); p.add_argument("--y", type=float, default=100)
    p.add_argument("--w", type=float, default=240); p.add_argument("--h", type=float, default=180)
    p.add_argument("-o", "--out", help="输出 JSON（默认覆盖原文件）")
    p = sub.add_parser("vote", help="给便签投票"); p.add_argument("file"); p.add_argument("id", type=int)
    p.add_argument("--delta", type=int, default=1); p.add_argument("-o", "--out")
    p = sub.add_parser("info", help="白板概览"); p.add_argument("file")
    p = sub.add_parser("arrange", help="选择排版: duplicate/delete/lock/unlock/front/back/forward/backward/"
                                       "align-left|right|top|bottom|center-h|center-v|center/distribute-h|v")
    p.add_argument("file"); p.add_argument("action"); p.add_argument("ids", nargs="+", type=int)
    p.add_argument("-o", "--out")
    p = sub.add_parser("fit", help="适应全板: 按屏幕尺寸算 zoom/offset 并存回 JSON")
    p.add_argument("file"); p.add_argument("--width", type=float, default=1100)
    p.add_argument("--height", type=float, default=560); p.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "templates": print("\n".join(core.TEMPLATES))
        elif a.cmd == "template":
            b = core.template(a.name); _write_board(b, a.out, a.format, a.embed_images)
            print(len(b.elements), "个元素")
            if a.json: b.save(a.json); print("JSON 已保存", a.json)
        elif a.cmd == "export":
            _write_board(core.Board.load(a.file), a.out, a.format, a.embed_images)
        elif a.cmd == "search":
            hits = core.Board.load(a.file).search_text(a.query)
            if not hits: print("未找到:", a.query); return 1
            for h in hits:
                print(f"#{h['id']} [{h['type']}] {h['text']} 中心=({h['center'][0]:.0f},{h['center'][1]:.0f})")
        elif a.cmd == "add-image":
            b = core.Board.load(a.file)
            e = b.add_image(a.x, a.y, a.image, a.w, a.h)
            if e["missing"]: print("警告: 图片文件不存在，已按缺失占位插入:", a.image, file=sys.stderr)
            b.save(a.out or a.file); print(f"图片元素 #{e['id']} 已插入 -> {a.out or a.file}")
        elif a.cmd == "vote":
            b = core.Board.load(a.file); v = b.vote_sticky(a.id, a.delta)
            if v is None: print("错误: 不是便签或 id 不存在:", a.id, file=sys.stderr); return 1
            b.save(a.out or a.file); print(f"便签 #{a.id} 投票数={v}")
        elif a.cmd == "arrange":
            b = core.Board.load(a.file); act = a.action
            if act == "duplicate": r = b.duplicate(a.ids); print("已复制, 新 id:", r)
            elif act == "delete": r = b.delete_many(a.ids); print("已删除", r, "个(锁定跳过)")
            elif act in ("lock", "unlock"): r = b.set_locked(a.ids, act == "lock"); print(act, r, "个")
            elif act in ("front", "back", "forward", "backward"): r = b.reorder(a.ids, act); print("图层", act, r, "个")
            elif act.startswith("align-"): r = b.align(a.ids, act[6:]); print("对齐", act, r, "个")
            elif act.startswith("distribute-"): r = b.distribute(a.ids, act[-1]); print("分布", act, r, "个")
            else: print("错误: 未知 arrange 动作:", act, file=sys.stderr); return 1
            if not r: print("提示: 无元素被处理(数量不足/已锁定/id 不存在)", file=sys.stderr)
            b.save(a.out or a.file)
        elif a.cmd == "fit":
            b = core.Board.load(a.file); vp = b.zoom_to_fit(a.width, a.height)
            b.save(a.out or a.file)
            print(f"适应全板 zoom={vp.zoom:.2f} offset=({vp.offset_x:.0f},{vp.offset_y:.0f}) -> {a.out or a.file}")
        elif a.cmd == "info":
            b = core.Board.load(a.file)
            from collections import Counter
            print(b.title, len(b.elements), "个元素", dict(Counter(e["type"] for e in b.elements)))
            print(f"视图 zoom={b.viewport.zoom:.2f} offset=({b.viewport.offset_x:.0f},{b.viewport.offset_y:.0f})")
            locked = [e["id"] for e in b.elements if e.get("locked")]
            if locked: print("锁定元素:", locked)
            for p in b.refresh_images(): print("图片缺失:", p)
            for e in b.sticky_ranking()[:5]:
                if e.get("votes"): print(f"👍{e['votes']} {e['text']} @{e.get('owner','')}")
    except Exception as e:
        print("错误:", e, file=sys.stderr); return 1
    return 0
