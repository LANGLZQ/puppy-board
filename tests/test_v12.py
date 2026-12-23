import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from boardcore import core
from boardcore.cli import main as cli_main

def board3():
    b = core.Board("t")
    a = b.add_shape("rect", 0, 0, 100, 50, "A")
    c = b.add_shape("rect", 200, 80, 100, 50, "B")
    d = b.add_sticky(500, 200, "便签", group="想法")
    return b, a["id"], c["id"], d["id"]

class SelectTest(unittest.TestCase):
    def test_box_intersect_and_contain(self):
        b, a, c, d = board3()
        self.assertEqual(b.select_in_rect(-10, -10, 250, 100), [a, c])
        self.assertEqual(b.select_in_rect(-10, -10, 150, 100, mode="contain"), [a])
        self.assertEqual(b.select_in_rect(250, 100, -10, -10), [a, c])  # 反向拖框
        with self.assertRaises(ValueError): b.select_in_rect(0,0,1,1,mode="x")
    def test_hit_test_topmost(self):
        b = core.Board(); b.add_shape("rect",0,0,200,200); top=b.add_shape("rect",50,50,200,200)
        self.assertEqual(b.hit_test(100,100), top["id"]); self.assertIsNone(b.hit_test(999,999))
    def test_locked_excluded_from_box_but_hit(self):
        b,a,c,d = board3(); b.set_locked([a], True)
        self.assertEqual(b.select_in_rect(-10,-10,1000,1000), [c,d])
        self.assertEqual(b.hit_test(50,25), a)
    def test_move_many_one_undo_and_locked_skip(self):
        b,a,c,d = board3(); b.set_locked([c], True); b._undo.clear()
        self.assertEqual(b.move_many([a,c], 10, 5), 1)
        self.assertEqual((b.get(a)["x"], b.get(c)["x"]), (10, 200))
        self.assertTrue(b.undo()); self.assertEqual(b.get(a)["x"], 0)
    def test_delete_many_and_locked(self):
        b,a,c,d = board3(); b.set_locked([a], True)
        self.assertEqual(b.delete_many([a,c]), 1); self.assertIsNotNone(b.get(a))
        self.assertFalse(b.delete(a)); self.assertFalse(b.move(a,1,1))
    def test_duplicate_offset_new_ids_one_undo(self):
        b,a,c,d = board3(); b._undo.clear()
        new = b.duplicate([a,d])
        self.assertEqual(len(new),2); self.assertNotIn(a,new)
        self.assertEqual(b.get(new[0])["x"], 24); self.assertEqual(b.get(new[1])["text"],"便签")
        self.assertTrue(b.undo()); self.assertEqual(len(b.elements),3)
    def test_duplicate_skips_locked(self):
        b,a,c,d = board3(); b.set_locked([a],True); self.assertEqual(b.duplicate([a]),[])
    def test_lock_persists_json(self):
        b,a,c,d = board3(); b.set_locked([a],True)
        b2 = core.Board.from_dict(json.loads(json.dumps(b.to_dict())))
        self.assertTrue(b2.get(a)["locked"])
    def test_align_left_top_center(self):
        b,a,c,d = board3(); b.align([a,c], "left"); self.assertEqual(b.get(c)["x"], 0)
        b.align([a,c], "top"); self.assertEqual(b.get(c)["y"], 0)
        b2,a2,c2,d2 = board3(); b2.align([a2,c2], "center-h")
        ca = core.element_center(b2.get(a2))[0]; cc = core.element_center(b2.get(c2))[0]
        self.assertAlmostEqual(ca, cc)
        self.assertEqual(b.align([a], "left"), 0)
        with self.assertRaises(ValueError): b.align([a,c], "diagonal")
    def test_distribute_h(self):
        b = core.Board(); ids=[b.add_shape("rect",x,0,50,50)["id"] for x in (0,90,400)]
        self.assertEqual(b.distribute(ids,"h"),3)
        centers=[core.element_center(b.get(i))[0] for i in ids]
        self.assertAlmostEqual(centers[1]-centers[0], centers[2]-centers[1])
        self.assertEqual(b.distribute(ids[:2],"h"),0)
    def test_reorder(self):
        b,a,c,d = board3(); b.reorder([a],"front")
        self.assertEqual([e["id"] for e in b.elements], [c,d,a])
        b.reorder([a],"backward"); self.assertEqual([e["id"] for e in b.elements],[c,a,d])
        b.reorder([a],"back"); self.assertEqual([e["id"] for e in b.elements],[a,c,d])
        b.reorder([a],"forward"); self.assertEqual([e["id"] for e in b.elements],[c,a,d])
    def test_zoom_to_fit(self):
        b,a,c,d = board3(); vp=b.zoom_to_fit(1100,560,padding=40)
        for e in b.elements:
            x0,y0,x1,y1 = core.element_bounds(e)
            for x,y in ((x0,y0),(x1,y1)):
                sx,sy = vp.canvas_to_screen(x,y)
                self.assertTrue(-1 <= sx <= 1101 and -1 <= sy <= 561, (sx,sy))
        empty=core.Board(); self.assertEqual(empty.zoom_to_fit().zoom,1.0)
    def test_undo_limit(self):
        b=core.Board()
        for i in range(150): b.add_text(i,i,"x")
        self.assertLessEqual(len(b._undo), core.Board.UNDO_LIMIT)
    def test_translate_no_snap_drag(self):
        b,a,c,d=board3(); b._undo.clear(); b.push_undo()
        b.translate([a],5,5); b.translate([a],5,5)
        self.assertEqual(b.get(a)["x"],10); b.undo(); self.assertEqual(b.get(a)["x"],0)
    def test_cli_arrange_and_fit(self):
        with tempfile.TemporaryDirectory() as td:
            f=os.path.join(td,"b.json"); b,a,c,d=board3(); b.save(f)
            self.assertEqual(cli_main(["arrange",f,"align-left",str(a),str(c)]),0)
            self.assertEqual(core.Board.load(f).get(c)["x"],0)
            self.assertEqual(cli_main(["arrange",f,"duplicate",str(a)]),0)
            self.assertEqual(len(core.Board.load(f).elements),4)
            self.assertEqual(cli_main(["arrange",f,"lock",str(a)]),0)
            self.assertTrue(core.Board.load(f).get(a)["locked"])
            self.assertEqual(cli_main(["fit",f,"--width","800","--height","600"]),0)
            self.assertGreater(core.Board.load(f).viewport.zoom,0)
            self.assertEqual(cli_main(["arrange",f,"bogus",str(a)]),1)
    def test_old_json_no_locked_field(self):
        b=core.Board.from_dict({"title":"旧","elements":[{"id":1,"type":"rect","x":0,"y":0,"w":10,"h":10,"color":"#000"}]})
        self.assertEqual(b.select_in_rect(-5,-5,20,20),[1]); self.assertTrue(b.move(1,3,3))
if __name__=="__main__": unittest.main()
