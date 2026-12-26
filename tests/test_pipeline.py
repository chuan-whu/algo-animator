"""使用隔离的微型轨迹验证构建和验收，无需本地 works 或网络。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright, Error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/algo-animator/scripts"))
from build_html import build, MODES
from export_video import export_video, find_ffmpeg, verify_media
from verify_html import inspect_frame, offline, verify
from verify_trace import read_json, compare, validate, partition


class PipelineTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.trace = self.dir / "trace.json"
        self.data = {
            "meta": {
                "algorithm": "回归测试 </script> <script>throw Error(1)</script>",
                "seed": 0, "paper_doi": None, "source_ref": "test",
                "generated_at": "2026-01-01T00:00:00Z", "params": {},
                "checks": [{"path": "p", "min": 0, "max": 1, "length": 2, "row_sum": 1}],
            },
            "p": [[.4, .6], [.7, .3]]
        }
        self.trace.write_text(json.dumps(self.data), encoding="utf-8")
        (self.dir / "scene.js").write_text("""
            function createScene(data, kit) {
              return {
                title:"轨迹测试", panes:["甲","乙"],
                steps:[{title:"第一步", duration:1, caption:"说明", captionAt:.4,
                        formula:{num:1, den:2},formulaAt:.7},{title:"第二步",duration:2}],
                variants:[{title:"行 1",row:0},{title:"行 2",row:1}],
                draw({ctx,index,t,pane,variant,label}) {
                  const a=data.p[variant.row];
                  kit.chart(ctx,[10,40,200,100],a,{domain:[0,1]});
                  kit.circle(ctx,[40+200*t,220],10,"#1676aa");
                  label([10,20],String(index+pane));
                }
              };
            }""", encoding="utf-8")

    def test_trace_failures(self):
        self.assertEqual(validate(read_json(self.trace)), 1)
        for value in ([[.4,.7],[.8,.2]], [[1.1,-.1],[0,1]], [[1]]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate({**self.data, "p": value})
        for text in ("[NaN]", "[1e500]", '{"p":1,"p":2}'):
            self.trace.write_text(text, encoding="utf-8")
            with self.assertRaises(ValueError):
                read_json(self.trace)
        with self.assertRaisesRegex(ValueError, "labels"):
            compare({"labels":[1]}, {"labels":[True]})
        compare(partition([5,2,2,-1]), partition([2,0,0,-1]))
        for labels in ([0,1,0,-1], [0,1,1,2]):
            with self.assertRaises(ValueError):
                compare(partition([5,2,2,-1]), partition(labels))

    def test_protect_old_work(self):
        original = self.dir / "index.html"
        original.write_text("original", encoding="utf-8")
        with self.assertRaises(ValueError):
            build(self.dir, "lecture")
        self.assertEqual(original.read_text(), "original")

    def test_all_templates_and_faults(self):
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            for mode in MODES:
                with self.subTest(mode=mode):
                    path = build(self.dir, mode)
                    page.goto(path.as_uri()+"?export=1")
                    self.assertFalse(errors)
                    self.assertEqual(page.evaluate("TRACE"), self.data)
                    self.assertFalse(inspect_frame(page, 1, .55, True))
                    self.assertEqual(page.locator("canvas").count(), 2 if mode == "comparison" else 1)
            page.evaluate("""() => {
                document.body.insertAdjacentHTML('beforeend',
                '<button style="position:fixed;top:1px">control</button>'+
                '<div style="position:fixed;width:5px;height:10px;overflow:hidden">clipping</div>');
            }""")
            problems = inspect_frame(page, 0, .1, True)
            self.assertTrue(any("visible control" in msg for msg in problems))
            self.assertTrue(any("clipped" in msg for msg in problems))
            page.evaluate("TRACE.p[0][0]=1.1")
            with self.assertRaisesRegex(Error, "图表范围"):
                inspect_frame(page, 1, .9, True)
            blocked = []
            offline(page, path.as_uri(), blocked)
            page.goto(path.as_uri())
            # 使用独立本地文档验证拦截，不依赖内联 CSP。
            page.goto("about:blank")
            page.evaluate("""() => new Promise(resolve => {
                let img=new Image(); img.onerror=()=>resolve(true);
                img.src='https://example.invalid/test.png';
            })""")
            self.assertIn("https://example.invalid/test.png", blocked)
            browser.close()

    def test_reveal_and_canvas(self):
        path = build(self.dir, "lecture")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.goto(path.as_uri()+"?export=1")
            for t in (.9, .1, .5):
                self.assertFalse(inspect_frame(page, 0, t/3, True))
                self.assertEqual(page.is_visible("article p"), t >= .4)
                self.assertEqual(page.is_visible(".formula-box"), t >= .7)
            browser.close()
        verify(path, self.dir/"crop", scale=1, canvas_only=True)

    def test_full_qa_and_stale_data(self):
        path = build(self.dir, "interactive")
        report = verify(path, self.dir/"frames", scale=1)
        self.assertEqual(report["checks"], 40)
        self.assertEqual(report["trace_sync"], "full")
        self.assertTrue(Path(report["timeline"]).exists())
        self.data["p"][1] = [.5,.5]
        self.trace.write_text(json.dumps(self.data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, r"TRACE\.p\[1\]"):
            verify(path, self.dir/"frames", scale=1)

    def test_media_checks(self):
        path = build(self.dir, "ppt")
        mp4, gif = self.dir / "out.mp4", self.dir / "out.gif"
        verify(path, self.dir/"frames", scale=1)
        export_video(path, mp4, gif, scale=.5, duration=1, fps=8, gif_fps=4, gif_width=320)
        for size, count, duration in [((320,180),8,1), ((640,360),9,1), ((640,360),8,2)]:
            with self.assertRaises(RuntimeError):
                verify_media(find_ffmpeg(), mp4, size, count, 8, duration)


if __name__ == "__main__":
    unittest.main()
