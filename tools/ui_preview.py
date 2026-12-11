"""Screenshots of the window with a fake back end (design check; not part of the app).
python tools/ui_preview.py out_dir"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "repress" / "gui" / "web" / "index.html"
MOCK = r"""
window.__state = %s;
const files = [
  {id:"a1", path:"D:\\Vinyl rips\\Kerri Chandler - Rain (Original Mix).mp3", name:"Kerri Chandler - Rain (Original Mix).mp3", folder:"D:\\Vinyl rips", size:1},
  {id:"a2", path:"D:\\Vinyl rips\\Ron Trent - Altered States.flac", name:"Ron Trent - Altered States.flac", folder:"D:\\Vinyl rips", size:1},
  {id:"a3", path:"D:\\Vinyl rips\\Jaydee - Plastic Dreams (Long Version).wav", name:"Jaydee - Plastic Dreams (Long Version).wav", folder:"D:\\Vinyl rips", size:1},
  {id:"a4", path:"D:\\Vinyl rips\\Carl Craig - At Les.aiff", name:"Carl Craig - At Les.aiff", folder:"D:\\Vinyl rips\\Planet E", size:1},
];
window.pywebview = { api: {
  init: async () => ({version:"0.1.0", name:"Repress", lang: window.__state.lang, ai:true, exts:[".mp3"],
    options:{quality: window.__state.quality, clicks:true, noise:"light", hum:"auto", highs:true, master:"off", output: window.__state.output, backup_dir:"C:\\Users\\Robert\\Music\\Repress originals", suffix:" (restored)"},
    queued: window.__state.jobs ? files : []}),
  save_settings: async () => null, pick_files: async () => [], pick_folder: async () => "", remove: async () => null,
  start: async () => true, stop: async () => null, compare: async () => ({before:"data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=", after:"data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA="}), reveal: async () => null, undo: async () => true,
}};
"""
STATES = {
    "empty": {"lang": "en", "quality": "fast", "output": "copy", "jobs": False},
    "busy-nl": {"lang": "nl", "quality": "best", "output": "replace", "jobs": True},
}
AFTER = """
app.event('progress', {id:'a1', step:'write', frac:1, eta:null});
app.event('finished', {id:'a1', status:'done', result:{ok:true, file:'D:/Vinyl rips/a.mp3', out:'D:/Vinyl rips/Kerri Chandler - Rain (Original Mix).mp3', backup:'C:/x', error:'', seconds:83, clicks:214, hum_hz:[50,100], top_khz_before:16.4, highs_restored:true, lufs_before:-17.2, lufs_after:-9.0, shift:0}});
app.event('finished', {id:'a4', status:'failed', result:{ok:false, error_code:'timing', error:'timing could not be matched for certain (37 samples); original left alone'}});
S.running = true; app.event('progress', {id:'a2', step:'highs', frac:0.62, eta:146});
renderSettings();
"""
out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, st in STATES.items():
        pg = b.new_page(viewport={"width": 1080, "height": 720})
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        import json
        pg.add_init_script(MOCK % json.dumps(st))
        pg.goto(WEB.as_uri())
        pg.wait_for_timeout(600)
        if st["jobs"]:
            pg.evaluate(AFTER)
            pg.wait_for_timeout(300)
            pg.click("[data-ab=a1]")
            pg.wait_for_timeout(400)
            pg.click("[data-side=before]")
        pg.screenshot(path=str(out / f"{name}.png"))
        print(name, "errors:", errs)
    b.close()
