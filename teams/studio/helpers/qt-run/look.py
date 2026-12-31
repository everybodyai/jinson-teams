"""Opens a window, does the steps, and writes down what is on it: run by qt_run.py, shut away."""
import json
import os
import sys
import traceback
from pathlib import Path

work = json.loads(Path("/out/work.json").read_text(encoding="utf-8"))
if work.get("today"):
    os.environ["APP_TODAY"] = work["today"]
os.environ["QT_SCALE_FACTOR"] = "1"
import drive  # noqa: E402

said = {"problem": "", "stopped": "", "views": []}


def view(app, name):
    app.wait(60)
    app.picture().save(f"/out/{len(said['views'])}.png")
    said["views"].append({"name": name, "size": [app.window.width(), app.window.height()], "faults": app.faults(),
                          "seen": [f"{k}: {t}" for k, t, _ in app.seen()], "over": app.top() is not app.window})


def tour(app):
    """Every place of the window, light, dark and narrow."""
    pages = list(getattr(app.window, "pages", {})) or [""]
    for look, width, height in (("light", 1280, 800), ("dark", 1280, 800), ("light", 1000, 700)):
        app.look(look)
        app.window.resize(width, height)
        for p in pages:
            if p:
                app.window.go(p)
            view(app, f"{p or 'window'}, {look}, {width} by {height}")


try:
    app = drive.App(work["file"], "/tmp/home", work["width"], work["height"], work.get("look"))
    for n, s in enumerate(work["steps"], 1):
        try:
            app.step(s)
        except drive.Failed as e:
            said["stopped"] = f"{n}, {json.dumps(s, ensure_ascii=False)}: {e}"
            break
    if work.get("tour") and not said["stopped"]:
        tour(app)
    else:
        view(app, "")
    said["title"] = app.window.windowTitle()
except BaseException:
    said["problem"] = traceback.format_exc()
Path("/out/seen.json").write_text(json.dumps(said), encoding="utf-8")
sys.stdout.flush()
os._exit(0)
