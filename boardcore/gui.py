import os
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox
from . import core
BG = "#f4f7fb"; ACC = "#3b82f6"

def run():
    root = tk.Tk(); root.title("小狗白板 v1.2.0"); root.geometry("1140x760"); root.configure(bg=BG)
    board = core.template("brainstorm")
    tool = tk.StringVar(value="select"); color = tk.StringVar(value=core.COLORS[0])
    group = tk.StringVar(value="想法")
    highlight = {"id": None}; photos = {}; selection = set()

    bar = tk.Frame(root, bg=BG); bar.pack(fill="x", padx=10, pady=6)
    for label, val in [("选择", "select"), ("手绘", "pen"), ("矩形", "rect"), ("椭圆", "ellipse"), ("菱形", "diamond"),
                       ("便签", "sticky"), ("文本", "text"), ("连线", "arrow"),
                       ("平移", "pan"), ("投票👍", "vote")]:
        tk.Radiobutton(bar, text=label, variable=tool, value=val, bg=BG).pack(side="left")
    for c in core.COLORS:
        tk.Radiobutton(bar, text="  ", variable=color, value=c, bg=c, selectcolor=c).pack(side="left", padx=2)
    tk.Label(bar, text="便签组", bg=BG).pack(side="left", padx=(8, 2))
    ttk.Combobox(bar, textvariable=group, values=list(core.STICKY_GROUPS), state="readonly", width=7).pack(side="left")

    canvas = tk.Canvas(root, bg="white", width=1100, height=560, highlightthickness=1, highlightbackground="#d1d5db")
    canvas.pack(padx=10, fill="both", expand=True)
    status = tk.Label(root, text="", bg=BG, anchor="w"); status.pack(fill="x", padx=10)

    def S(x, y): return board.viewport.canvas_to_screen(x, y)
    def C(x, y): return board.viewport.screen_to_canvas(x, y)
    def z(v): return v * board.viewport.zoom

    def draw():
        canvas.delete("all"); photos.clear()
        # 网格点（随视图移动，示意无限画布）
        step = 50 * board.viewport.zoom
        if step >= 12:
            ox = board.viewport.offset_x % step; oy = board.viewport.offset_y % step
            w, h = canvas.winfo_width(), canvas.winfo_height()
            x = ox
            while x < w:
                y = oy
                while y < h:
                    canvas.create_oval(x-1, y-1, x+1, y+1, fill="#e5e7eb", outline="")
                    y += step
                x += step
        for e in board.elements:
            t = e["type"]
            if t == "pen":
                if len(e["points"]) > 1:
                    canvas.create_line([v for p in e["points"] for v in S(p[0], p[1])],
                                       fill=e["color"], width=max(1, z(e.get("width", 3))), smooth=True)
            elif t == "rect":
                x0, y0 = S(e["x"], e["y"]); x1, y1 = S(e["x"]+e["w"], e["y"]+e["h"])
                canvas.create_rectangle(x0, y0, x1, y1, outline=e["color"],
                                        fill="" if e.get("fill") == "none" else e["fill"], width=2)
            elif t == "ellipse":
                x0, y0 = S(e["x"], e["y"]); x1, y1 = S(e["x"]+e["w"], e["y"]+e["h"])
                canvas.create_oval(x0, y0, x1, y1, outline=e["color"],
                                   fill="" if e.get("fill") == "none" else e["fill"], width=2)
            elif t == "diamond":
                cx, cy = e["x"]+e["w"]/2, e["y"]+e["h"]/2
                pts = [S(cx, e["y"]), S(e["x"]+e["w"], cy), S(cx, e["y"]+e["h"]), S(e["x"], cy)]
                canvas.create_polygon([v for p in pts for v in p], outline=e["color"], fill="", width=2)
            elif t == "sticky":
                x0, y0 = S(e["x"], e["y"]); x1, y1 = S(e["x"]+e["w"], e["y"]+e["h"])
                canvas.create_rectangle(x0, y0, x1, y1, fill=e["color"], outline="#d1d5db")
                canvas.create_text(x0+8, y0+8, text=e["text"], anchor="nw", width=max(40, z(140)),
                                   font=("", max(8, int(z(13)))))
                meta = " ".join(x for x in [e.get("group", ""),
                                ("@" + e["owner"]) if e.get("owner") else "",
                                (f"👍{e['votes']}") if e.get("votes") else ""] if x)
                if meta:
                    canvas.create_text(x0+8, y1-8, text=meta, anchor="sw", fill="#374151",
                                       font=("", max(8, int(z(11)))))
            elif t == "text":
                x0, y0 = S(e["x"], e["y"])
                canvas.create_text(x0, y0, text=e["text"], anchor="nw", fill=e["color"],
                                   font=("", max(8, int(z(e.get("size", 18))))))
            elif t == "arrow":
                x0, y0 = S(e["x1"], e["y1"]); x1, y1 = S(e["x2"], e["y2"])
                canvas.create_line(x0, y0, x1, y1, fill=e["color"], width=2, arrow="last")
            elif t == "image":
                x0, y0 = S(e["x"], e["y"]); x1, y1 = S(e["x"]+e["w"], e["y"]+e["h"])
                shown = False
                if not e.get("missing") and os.path.splitext(e["path"])[1].lower() in (".png", ".gif"):
                    try:
                        img = tk.PhotoImage(file=e["path"])
                        fx = max(1, int(img.width() / max(1, x1-x0))); fy = max(1, int(img.height() / max(1, y1-y0)))
                        if fx > 1 or fy > 1: img = img.subsample(max(fx, fy))
                        photos[e["id"]] = img
                        canvas.create_image(x0, y0, image=img, anchor="nw"); shown = True
                    except Exception:
                        shown = False
                if not shown:
                    canvas.create_rectangle(x0, y0, x1, y1, fill="#f3f4f6",
                                            outline="#ef4444" if e.get("missing") else ACC, dash=(6, 4))
                    label = ("图片缺失: " if e.get("missing") else "图片: ") + os.path.basename(e["path"])
                    if not e.get("missing"): label += "\n(JPG 等格式 GUI 占位显示，SVG 正常引用)"
                    canvas.create_text(x0+8, y0+8, text=label, anchor="nw", fill="#374151", width=max(40, z(220)))
            if t in ("rect", "ellipse", "diamond") and e.get("text"):
                cx, cy = S(e["x"]+e["w"]/2, e["y"]+e["h"]/2)
                canvas.create_text(cx, cy, text=e["text"], font=("", max(8, int(z(14)))))
            if e["id"] in selection:
                bx0, by0, bx1, by1 = core.element_bounds(e)
                x0, y0 = S(bx0-4, by0-4); x1, y1 = S(bx1+4, by1+4)
                canvas.create_rectangle(x0, y0, x1, y1, outline=ACC, width=2)
            if e.get("locked"):
                bx0, by0, bx1, by1 = core.element_bounds(e)
                lx, ly = S(bx1, by0); canvas.create_text(lx, ly, text="🔒", anchor="se", font=("", 11))
            if highlight["id"] == e["id"]:
                bx0, by0, bx1, by1 = core.element_bounds(e)
                x0, y0 = S(bx0-6, by0-6); x1, y1 = S(bx1+6, by1+6)
                canvas.create_rectangle(x0, y0, x1, y1, outline="#ef4444", width=3, dash=(8, 4))
        status.config(text=f"{board.title} · {len(board.elements)} 个元素 · 已选 {len(selection)} · 缩放 {board.viewport.zoom*100:.0f}%"
                           " · 选择工具: 点选/Shift加选/拖空白框选/拖元素移动 · Ctrl+D复制 Del删除 Ctrl+A全选 方向键微移")

    state = {}
    def press(ev):
        cx, cy = C(ev.x, ev.y)
        state["start"] = (cx, cy); state["screen"] = (ev.x, ev.y); state["points"] = [(cx, cy)]
        state["box"] = None; state["dragging"] = False
        if tool.get() == "select":
            hit = board.hit_test(cx, cy)
            shift = bool(ev.state & 0x0001)
            if hit is not None:
                if shift:
                    selection.discard(hit) if hit in selection else selection.add(hit)
                elif hit not in selection:
                    selection.clear(); selection.add(hit)
                state["dragging"] = bool(selection); state["last"] = (cx, cy); state["moved"] = False
            elif not shift:
                selection.clear()
            draw(); return
        if tool.get() in ("sticky", "text"):
            text = simpledialog.askstring("输入文字", "内容：", parent=root)
            if text:
                if tool.get() == "sticky":
                    owner = simpledialog.askstring("负责人", "负责人（可留空）：", parent=root) or ""
                    board.add_sticky(cx, cy, text, group=group.get(), owner=owner)
                else:
                    board.add_text(cx, cy, text, color.get())
                draw()
        elif tool.get() == "vote":
            for e in reversed(board.elements):
                if e["type"] == "sticky" and e["x"] <= cx <= e["x"]+e["w"] and e["y"] <= cy <= e["y"]+e["h"]:
                    board.vote_sticky(e["id"]); draw(); break
    def drag(ev):
        if tool.get() == "select" and not state.get("mid"):
            cx, cy = C(ev.x, ev.y)
            if state.get("dragging"):
                lx, ly = state.get("last", (cx, cy))
                if (cx - lx, cy - ly) != (0, 0):
                    if not state.get("moved"): board.push_undo(); state["moved"] = True
                    board.translate(selection, cx - lx, cy - ly); state["last"] = (cx, cy)
            else:
                x0, y0 = state.get("start", (cx, cy)); state["box"] = (x0, y0, cx, cy)
            draw()
            if state.get("box"):
                bx0, by0, bx1, by1 = state["box"]
                sx0, sy0 = S(bx0, by0); sx1, sy1 = S(bx1, by1)
                canvas.create_rectangle(sx0, sy0, sx1, sy1, outline=ACC, dash=(5, 3),
                                        fill="#dbeafe", stipple="gray25")
        elif tool.get() == "pan" or state.get("mid"):
            sx, sy = state.get("screen", (ev.x, ev.y))
            board.viewport.pan(ev.x - sx, ev.y - sy); state["screen"] = (ev.x, ev.y); draw()
        elif tool.get() == "pen":
            state.setdefault("points", []).append(C(ev.x, ev.y))
    def release(ev):
        state["mid"] = False
        if tool.get() == "select":
            if state.get("box"):
                shift = bool(ev.state & 0x0001)
                found = board.select_in_rect(*state["box"])
                if not shift: selection.clear()
                selection.update(found); state["box"] = None
            state["dragging"] = False; draw(); return
        x0, y0 = state.get("start", C(ev.x, ev.y)); cx, cy = C(ev.x, ev.y); t = tool.get()
        if t == "pen" and len(state.get("points", [])) > 1: board.add_pen(state["points"], color.get())
        elif t in ("rect", "ellipse", "diamond") and abs(cx-x0) > 8:
            board.add_shape(t, min(x0, cx), min(y0, cy), abs(cx-x0), abs(cy-y0), "", color.get())
        elif t == "arrow": board.add_arrow(x0, y0, cx, cy, color.get())
        draw()
    def wheel(ev):
        factor = 1.1 if (getattr(ev, "delta", 0) > 0 or getattr(ev, "num", 0) == 4) else 1/1.1
        board.viewport.zoom_at(ev.x, ev.y, factor); draw()
    canvas.bind("<ButtonPress-1>", press); canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", release)
    canvas.bind("<ButtonPress-2>", lambda ev: (state.update(mid=True, screen=(ev.x, ev.y))))
    canvas.bind("<B2-Motion>", drag); canvas.bind("<ButtonRelease-2>", release)
    canvas.bind("<MouseWheel>", wheel); canvas.bind("<Button-4>", wheel); canvas.bind("<Button-5>", wheel)

    bar2 = tk.Frame(root, bg=BG); bar2.pack(pady=6)
    tpl = ttk.Combobox(bar2, values=core.TEMPLATES, state="readonly", width=12); tpl.current(0); tpl.pack(side="left", padx=4)
    def load_tpl():
        nonlocal board; board = core.template(tpl.get()); highlight["id"] = None; selection.clear(); draw()
    def insert_image():
        p = filedialog.askopenfilename(filetypes=[("图片", "*.png *.jpg *.jpeg *.gif *.bmp *.webp"), ("全部", "*.*")])
        if p:
            cx, cy = C(canvas.winfo_width()/2 - 120, canvas.winfo_height()/2 - 90)
            e = board.add_image(cx, cy, p)
            if e["missing"]: messagebox.showwarning("图片缺失", "文件不存在，已按占位插入：" + p)
            draw()
    def do_search():
        q = search_var.get().strip()
        hits = board.search_text(q)
        if not hits:
            messagebox.showinfo("查找", f"未找到「{q}」"); return
        h = hits[0]; highlight["id"] = h["id"]
        board.viewport.center_on(h["center"][0], h["center"][1], canvas.winfo_width(), canvas.winfo_height())
        draw(); status.config(text=f"找到 {len(hits)} 处，已定位 #{h['id']}「{h['text']}」")
    def save_as(ext, writer, binary=False):
        p = filedialog.asksaveasfilename(defaultextension=ext, filetypes=[(ext[1:].upper(), "*" + ext)])
        if p:
            data = writer()
            open(p, "wb" if binary else "w", **({} if binary else {"encoding": "utf-8"})).write(data)
            messagebox.showinfo("完成", "已导出 " + p)
    def open_json():
        nonlocal board
        p = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if p:
            board = core.Board.load(p); highlight["id"] = None; selection.clear(); draw()
            miss = board.refresh_images()
            if miss: messagebox.showwarning("图片缺失", "以下图片文件不存在：\n" + "\n".join(miss))
    def zoom_btn(f):
        board.viewport.zoom_at(canvas.winfo_width()/2, canvas.winfo_height()/2, f); draw()
    for label, fn in [("载入模板", load_tpl), ("插入图片", insert_image),
                      ("撤销", lambda: (board.undo(), draw())), ("重做", lambda: (board.redo(), draw())),
                      ("放大＋", lambda: zoom_btn(1.25)), ("缩小－", lambda: zoom_btn(0.8)),
                      ("重置视图", lambda: (board.viewport.reset(), draw())),
                      ("导出SVG", lambda: save_as(".svg", lambda: board.export_svg(embed_images=True))),
                      ("导出PNG", lambda: save_as(".png", lambda: board.export_png(), binary=True)),
                      ("导出MD", lambda: save_as(".md", lambda: board.export_markdown())),
                      ("保存JSON", lambda: save_as(".json", lambda: __import__("json").dumps(board.to_dict(), ensure_ascii=False, indent=2))),
                      ("打开JSON", open_json)]:
        tk.Button(bar2, text=label, command=fn, bg=ACC, fg="white", padx=7, pady=4).pack(side="left", padx=3)
    bar3 = tk.Frame(root, bg=BG); bar3.pack(pady=2)
    def sel_op(fn, keep=True):
        def go():
            r = fn(sorted(selection))
            if not keep: selection.clear()
            elif isinstance(r, list): selection.clear(); selection.update(r)
            draw()
        return go
    for label, fn in [("复制选中", sel_op(lambda ids: board.duplicate(ids))),
                      ("删除选中", sel_op(lambda ids: board.delete_many(ids), keep=False)),
                      ("锁定", sel_op(lambda ids: board.set_locked(ids, True))),
                      ("解锁", sel_op(lambda ids: board.set_locked(ids, False))),
                      ("置于顶层", sel_op(lambda ids: board.reorder(ids, "front"))),
                      ("上移一层", sel_op(lambda ids: board.reorder(ids, "forward"))),
                      ("下移一层", sel_op(lambda ids: board.reorder(ids, "backward"))),
                      ("左对齐", sel_op(lambda ids: board.align(ids, "left"))),
                      ("顶对齐", sel_op(lambda ids: board.align(ids, "top"))),
                      ("水平居中", sel_op(lambda ids: board.align(ids, "center-h"))),
                      ("垂直居中", sel_op(lambda ids: board.align(ids, "center-v"))),
                      ("水平分布", sel_op(lambda ids: board.distribute(ids, "h"))),
                      ("垂直分布", sel_op(lambda ids: board.distribute(ids, "v"))),
                      ("适应全板", lambda: (board.zoom_to_fit(canvas.winfo_width(), canvas.winfo_height()), draw()))]:
        tk.Button(bar3, text=label, command=fn, bg="white", fg="#111827", padx=6, pady=3).pack(side="left", padx=2)
    def on_key(ev):
        if isinstance(root.focus_get(), (tk.Entry, ttk.Combobox)): return
        k = ev.keysym
        if k == "Delete" or k == "BackSpace":
            board.delete_many(sorted(selection)); selection.clear()
        elif k.lower() == "d" and (ev.state & 0x0004):
            new = board.duplicate(sorted(selection))
            if new: selection.clear(); selection.update(new)
        elif k.lower() == "a" and (ev.state & 0x0004):
            selection.clear(); selection.update(e["id"] for e in board.elements if not e.get("locked"))
        elif k == "Escape": selection.clear()
        elif k in ("Left", "Right", "Up", "Down"):
            step = 10 if (ev.state & 0x0001) else 1
            board.move_many(sorted(selection),
                            step if k == "Right" else -step if k == "Left" else 0,
                            step if k == "Down" else -step if k == "Up" else 0)
        else: return
        draw()
    root.bind("<Key>", on_key)
    search_var = tk.StringVar()
    tk.Entry(bar2, textvariable=search_var, width=14).pack(side="left", padx=(10, 2))
    tk.Button(bar2, text="查找定位", command=do_search, bg="#10b981", fg="white", padx=7, pady=4).pack(side="left")
    root.bind("<Configure>", lambda ev: draw() if ev.widget is root else None)
    draw(); root.mainloop()
