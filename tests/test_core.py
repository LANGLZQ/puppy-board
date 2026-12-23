import os, sys, tempfile, unittest
sys.path.insert(0,os.path.join(os.path.dirname(__file__),".."))
from boardcore import core
class T(unittest.TestCase):
    def test_add_all(self):
        b=core.Board(); b.add_pen([(0,0),(10,10)]); b.add_shape("rect",0,0,100,50,"框")
        b.add_shape("ellipse",0,0,80,40); b.add_shape("diamond",0,0,80,40)
        b.add_text(5,5,"你好"); b.add_sticky(10,10,"便签"); b.add_arrow(0,0,50,50)
        self.assertEqual(len(b.elements),7)
    def test_bad_shape(self): self.assertRaises(ValueError,core.Board().add_shape,"star",0,0,1,1)
    def test_undo_redo(self):
        b=core.Board(); b.add_text(0,0,"a"); b.add_text(0,0,"b")
        self.assertTrue(b.undo()); self.assertEqual(len(b.elements),1)
        self.assertTrue(b.redo()); self.assertEqual(len(b.elements),2)
        b.undo(); b.undo(); self.assertFalse(b.undo())
    def test_delete_move(self):
        b=core.Board(); e=b.add_shape("rect",10,10,50,50); b.move(e["id"],5,7)
        self.assertEqual((b.elements[0]["x"],b.elements[0]["y"]),(15,17))
        self.assertTrue(b.delete(e["id"])); self.assertEqual(b.elements,[])
    def test_svg_escape(self):
        b=core.Board("t<>&"); b.add_text(0,20,"<script>"); svg=b.export_svg()
        self.assertIn("&lt;script&gt;",svg); self.assertNotIn("<script>",svg); self.assertTrue(svg.startswith("<svg"))
    def test_svg_sticky_arrow(self):
        b=core.Board(); b.add_sticky(0,0,"hi"); b.add_arrow(0,0,9,9); svg=b.export_svg()
        self.assertIn("hi",svg); self.assertIn("marker-end",svg)
    def test_templates(self):
        for name in core.TEMPLATES:
            b=core.template(name); self.assertGreater(len(b.elements),2,name); self.assertIn("<svg",b.export_svg())
    def test_bad_template(self): self.assertRaises(ValueError,core.template,"nope")
    def test_save_load(self):
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,"b.json"); core.template("kanban").save(p)
            b=core.Board.load(p); self.assertEqual(b.title,"看板"); self.assertGreater(len(b.elements),3)
if __name__=="__main__": unittest.main()
