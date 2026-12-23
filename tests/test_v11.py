import json, os, struct, sys, tempfile, unittest, zlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from boardcore import core
from boardcore.cli import main as cli_main

class ViewportT(unittest.TestCase):
    def test_roundtrip(self):
        v = core.Viewport(zoom=2.0, offset_x=30, offset_y=-10)
        sx, sy = v.canvas_to_screen(100, 50)
        self.assertEqual((sx, sy), (230, 90))
        self.assertEqual(v.screen_to_canvas(sx, sy), (100, 50))
    def test_zoom_at_anchor_and_clamp(self):
        v = core.Viewport()
        before = v.screen_to_canvas(400, 300)
        v.zoom_at(400, 300, 2.0)
        self.assertAlmostEqual(v.screen_to_canvas(400, 300)[0], before[0])
        self.assertAlmostEqual(v.screen_to_canvas(400, 300)[1], before[1])
        for _ in range(50): v.zoom_at(0, 0, 2.0)
        self.assertEqual(v.zoom, core.Viewport.MAX_ZOOM)
        for _ in range(50): v.zoom_at(0, 0, 0.5)
        self.assertEqual(v.zoom, core.Viewport.MIN_ZOOM)
    def test_elements_do_not_drift(self):
        b = core.template("kanban")
        before = json.dumps(b.elements, sort_keys=True)
        b.viewport.pan(120, -40); b.viewport.zoom_at(200, 200, 1.7); b.viewport.center_on(0, 0, 800, 600)
        self.assertEqual(json.dumps(b.elements, sort_keys=True), before)
    def test_viewport_persist_and_v1_compat(self):
        b = core.Board(); b.viewport.zoom_at(10, 10, 1.5); b.add_text(0, 0, "x")
        b2 = core.Board.from_dict(b.to_dict())
        self.assertAlmostEqual(b2.viewport.zoom, 1.5)
        old = {"title": "旧", "width": 1200, "height": 800,
               "elements": [{"id": 1, "type": "sticky", "x": 0, "y": 0, "w": 160, "h": 120, "text": "老便签", "color": "#fef08a"}]}
        b3 = core.Board.from_dict(old)
        self.assertEqual(b3.viewport.zoom, 1.0); self.assertIn("老便签", b3.export_svg())

class ImageT(unittest.TestCase):
    def _png_file(self, d):
        p = os.path.join(d, "pic.png")
        open(p, "wb").write(core.Board().export_png())
        return p
    def test_image_serialize_and_svg_ref(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._png_file(d); b = core.Board()
            e = b.add_image(10, 20, p, 200, 150)
            self.assertFalse(e["missing"])
            svg = b.export_svg()
            self.assertIn("<image", svg); self.assertIn(p, svg); self.assertNotIn("base64", svg)
            jp = os.path.join(d, "b.json"); b.save(jp)
            b2 = core.Board.load(jp)
            self.assertEqual(b2.elements[0]["path"], p); self.assertEqual(b2.elements[0]["w"], 200)
    def test_image_embed(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._png_file(d); b = core.Board(); b.add_image(0, 0, p)
            svg = b.export_svg(embed_images=True)
            self.assertIn("data:image/png;base64,", svg); self.assertIn("embedded image bytes:", svg)
    def test_missing_image_honest(self):
        b = core.Board(); e = b.add_image(0, 0, "/no/such/pic.png")
        self.assertTrue(e["missing"])
        self.assertIn("图片缺失: pic.png", b.export_svg(embed_images=True))
        self.assertIn("文件缺失", b.export_markdown())
        self.assertEqual(b.refresh_images(), ["/no/such/pic.png"])

class StickyT(unittest.TestCase):
    def test_group_color_owner_votes(self):
        b = core.Board()
        e = b.add_sticky(0, 0, "想法A", group="风险", owner="小明")
        self.assertEqual(e["color"], core.STICKY_GROUPS["风险"])
        self.assertEqual(b.vote_sticky(e["id"]), 1); self.assertEqual(b.vote_sticky(e["id"], 2), 3)
        self.assertEqual(b.vote_sticky(e["id"], -99), 0)
        self.assertIsNone(b.vote_sticky(999))
        svg = b.export_svg(); self.assertIn("风险", svg); self.assertIn("@小明", svg)
        b.vote_sticky(e["id"], 5); self.assertIn("👍5", b.export_svg())
    def test_ranking_and_meta_and_undo(self):
        b = core.Board()
        a = b.add_sticky(0, 0, "a"); c = b.add_sticky(200, 0, "c")
        b.vote_sticky(c["id"], 3); b.vote_sticky(a["id"], 1)
        self.assertEqual([e["text"] for e in b.sticky_ranking()], ["c", "a"])
        self.assertTrue(b.set_sticky_meta(a["id"], group="完成", owner="阿红"))
        self.assertEqual(b.get(a["id"])["color"], core.STICKY_GROUPS["完成"])
        b.undo(); self.assertEqual(b.get(a["id"]).get("owner", ""), "")
    def test_templates_carry_meta(self):
        for name in ("brainstorm", "kanban", "retro", "swot"):
            sts = [e for e in core.template(name).elements if e["type"] == "sticky"]
            self.assertTrue(sts and all(e.get("group") for e in sts), name)
        self.assertTrue(any(e.get("owner") for e in core.template("kanban").elements))

class ExportT(unittest.TestCase):
    def test_png_valid_and_nonblank(self):
        b = core.template("brainstorm"); b.add_image(-300, -200, "/no/x.png")
        data = b.export_png()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        w, h = struct.unpack(">II", data[16:24])
        self.assertGreater(w, 800); self.assertGreater(h, 400)
        # 解 IDAT 校验 CRC/尺寸与非全白
        pos, idat = 8, b""
        while pos < len(data):
            ln, tag = struct.unpack(">I", data[pos:pos+4])[0], data[pos+4:pos+8]
            body = data[pos+8:pos+8+ln]
            self.assertEqual(struct.unpack(">I", data[pos+8+ln:pos+12+ln])[0],
                             zlib.crc32(tag + body) & 0xffffffff)
            if tag == b"IDAT": idat += body
            pos += 12 + ln
        raw = zlib.decompress(idat)
        self.assertEqual(len(raw), h * (1 + w * 3))
        self.assertTrue(any(v != 255 for v in raw[::997]))
    def test_png_empty_board(self):
        self.assertTrue(core.Board().export_png().startswith(b"\x89PNG"))
    def test_markdown_outline(self):
        b = core.Board("会议")
        s1 = b.add_sticky(0, 0, "低票", group="想法"); s2 = b.add_sticky(0, 0, "高票", group="想法", owner="小明")
        b.vote_sticky(s2["id"], 4); b.add_text(0, 0, "标题文本"); b.add_arrow(0, 0, 9, 9, text="指向")
        md = b.export_markdown()
        self.assertIn("# 会议", md); self.assertLess(md.index("高票"), md.index("低票"))
        self.assertIn("👍4", md); self.assertIn("@小明", md); self.assertIn("标题文本", md)

class SearchT(unittest.TestCase):
    def test_search_locate(self):
        b = core.Board()
        b.add_sticky(100, 100, "发布计划", owner="小明"); b.add_shape("rect", 400, 300, 200, 100, "发布评审")
        b.add_text(0, 0, "无关")
        hits = b.search_text("发布")
        self.assertEqual(len(hits), 2)
        self.assertEqual(hits[0]["center"], (180, 160))
        self.assertEqual(hits[1]["center"], (500, 350))
        self.assertEqual(len(b.search_text("小明")), 1)
        self.assertEqual(b.search_text(""), []); self.assertEqual(b.search_text("不存在xyz"), [])
    def test_search_case_insensitive(self):
        b = core.Board(); b.add_text(0, 0, "Hello Board")
        self.assertEqual(len(b.search_text("hello")), 1)
        self.assertEqual(len(b.search_text("hello", case_sensitive=True)), 0)

class CliT(unittest.TestCase):
    def test_cli_exports_and_search_vote_image(self):
        with tempfile.TemporaryDirectory() as d:
            jp = os.path.join(d, "b.json")
            self.assertEqual(cli_main(["template", "retro", "-o", os.path.join(d, "b.png"), "--json", jp]), 0)
            self.assertTrue(open(os.path.join(d, "b.png"), "rb").read().startswith(b"\x89PNG"))
            self.assertEqual(cli_main(["export", jp, "-o", os.path.join(d, "b.md")]), 0)
            self.assertIn("复盘", open(os.path.join(d, "b.md"), encoding="utf-8").read())
            self.assertEqual(cli_main(["export", jp, "-o", os.path.join(d, "b.svg")]), 0)
            self.assertEqual(cli_main(["search", jp, "写在这里"]), 0)
            self.assertEqual(cli_main(["search", jp, "不存在xyz"]), 1)
            b = core.Board.load(jp)
            sid = next(e["id"] for e in b.elements if e["type"] == "sticky")
            self.assertEqual(cli_main(["vote", jp, str(sid), "--delta", "3"]), 0)
            self.assertEqual(core.Board.load(jp).get(sid)["votes"], 3)
            pic = os.path.join(d, "p.png"); open(pic, "wb").write(core.Board().export_png())
            self.assertEqual(cli_main(["add-image", jp, pic]), 0)
            self.assertEqual(core.Board.load(jp).elements[-1]["type"], "image")
            self.assertEqual(cli_main(["info", jp]), 0)
            self.assertEqual(cli_main(["export", jp, "-o", os.path.join(d, "x.zzz")]), 1)

if __name__ == "__main__": unittest.main()
