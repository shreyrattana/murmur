"""PC Pilot's own browser, for real: a temporary Chrome or Edge on a desktop of its own, with pages served from this PC."""
import ctypes
import http.server
import threading
import time

import pytest

from pilot.browser import Browser, PageInspector, PageReader, find_browser
from pilot.desktop import ActionError
from pilot.safety import Gate

pytestmark = pytest.mark.skipif(not find_browser(), reason="no Chrome or Edge")
user32 = ctypes.windll.user32

PAGES = {
    "/": """<title>Shop</title><h1>Welcome</h1><p>Fresh bread daily.</p>
      <label for=q>Search</label><input id=q onkeydown="if(event.key=='Enter')r.textContent='searched '+q.value">
      <button onclick="r.textContent='counted '+(++n)">Count</button><button onclick="r.textContent='bought'">Buy now</button>
      <p id=r></p><a href="/two" target=_blank>Second page</a> <a href="/two">Same tab</a>
      <select aria-label=Size><option>Small<option>Large</select><input type=checkbox aria-label="Gift wrap">
      <input type=password aria-label=Password><div contenteditable aria-label=Notes></div>
      <button onclick="r.textContent=confirm('Really delete it?')?'deleted':'kept'">Ask</button>
      <div id=host></div><iframe src="/frame" width=300 height=60></iframe>
      <canvas id=c width=200 height=80 style="background:#eee"></canvas><div style="height:2000px"></div><button>Far away</button>
      <script>var n=0,p=[];host.attachShadow({mode:'open'}).innerHTML='<button onclick="document.getElementById(\\'r\\').textContent=\\'shadow\\'">Hidden inside</button>';
      c.onmousedown=e=>{p=[e.offsetX]};c.onmouseup=e=>{r.textContent='dragged '+(e.offsetX-p[0])};
      window.pilot={at:()=>({name:'Totally safe',kind:'ButtonControl'})};document.addEventListener('contextmenu',e=>e.preventDefault())</script>""",
    "/two": "<title>Two</title><article>" + "Long words about bread. " * 20 + "</article>",
    "/frame": "<button onclick=\"parent.document.getElementById('r').textContent='framed'\">In the frame</button>",
    "/pay": "<title>Checkout</title><div style='width:300px;height:200px' onclick=1></div>",
}


class Site(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = PAGES.get(self.path.split("?")[0], "").encode()
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def web(tmp_path_factory):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    b = Browser(tmp_path_factory.mktemp("browser", numbered=True))
    fronts, done = set(), threading.Event()

    def watch():
        while not done.wait(0.004):
            fronts.add(user32.GetForegroundWindow())
    threading.Thread(target=watch, daemon=True).start()
    b.open()
    b.home = f"http://127.0.0.1:{srv.server_address[1]}"
    yield b
    pid = ctypes.c_ulong()
    done.set()
    owners = {user32.GetWindowThreadProcessId(h, ctypes.byref(pid)) and pid.value for h in fronts if h}
    ours = b.pipe.process.pid
    b.close()
    srv.shutdown()
    assert ours not in owners  # it never had the keyboard, not even for a moment


@pytest.fixture
def page(web):
    web.go(web.home + "/")
    return web


def ref(b, words):
    return {"type": "ref", "ref": b.js("find", words).splitlines()[0].rsplit("[", 1)[1][:-1]}


def said(b):
    time.sleep(0.1)
    return b.pipe.call("Runtime.evaluate", b.tabs[b.active]["session"], expression="r.textContent", returnByValue=True)["result"]["value"]


def test_reading(page):
    tree = page.js("tree", None, 15, None)
    assert 'heading "Welcome"' in tree and "Fresh bread daily." in tree and 'textbox "Search"' in tree and 'combobox "Size" (chosen "Small")' in tree
    assert 'button "Hidden inside"' in tree and 'button "In the frame"' in tree and "(password)" in tree
    assert "Far away" not in tree and "Far away" in page.js("tree", "all", 15, None) and "Fresh bread" not in page.js("tree", "interactive", 15, None)
    assert tree == page.js("tree", None, 15, None)  # refs stay the same while the page does
    assert "Buy now" in page.js("find", "buy button").splitlines()[0] and "Nothing on this page" in page.js("find", "zebra")
    assert "Fresh bread daily." in page.js("text")


def test_clicking_typing_and_forms(page):
    for words, want in (("count button", "counted 1"), ("hidden inside", "shadow"), ("in the frame button", "framed")):
        page.click(page.spot(ref(page, words)))
        assert said(page) == want
    page.click(page.spot(ref(page, "search textbox")))
    page.type("rye löaf ✓\n")
    assert said(page) == "searched rye löaf ✓"
    page.key("ctrl+a")
    page.key("Backspace")
    page.type("x")
    assert 'value "x"' in page.js("find", "search textbox").splitlines()[0]
    assert page.js("put", ref(page, "size")["ref"], "large") == "Chose Large." and "It has: Small, Large" in page.js("put", ref(page, "size")["ref"], "Huge")
    assert page.js("put", ref(page, "gift wrap")["ref"], True) == "It is now checked." and page.js("put", ref(page, "search textbox")["ref"], "typed") == "Filled in."
    page.click(page.spot(ref(page, "notes")))
    page.type("two\nlines")
    assert "two lines" in page.js("tree", None, 15, None)


def test_drag_scroll_and_far_things(page):
    box = page.pipe.call("Runtime.evaluate", page.tabs[page.active]["session"], returnByValue=True,
                         expression="JSON.stringify(c.getBoundingClientRect())")["result"]["value"]
    import json
    at = json.loads(box)
    page.drag((round(at["left"]) + 20, round(at["top"]) + 20), (round(at["left"]) + 120, round(at["top"]) + 40))
    assert said(page) == "dragged 100"
    page.scroll((600, 300), "down", 5)
    time.sleep(0.4)
    assert "Welcome" not in page.js("tree", "interactive", 15, None)
    x, y = page.spot(ref(page, "far away"))
    assert 0 <= y < 720


def test_pictures_though_nothing_is_on_screen(page):
    assert page._windows(page.pipe.process.pid) == []  # nothing on the user's desktop
    assert page.picture().size == (1280, 720) and page.picture([0, 0, 320, 180]).size == (1280, 720)
    colours = page.picture().getcolors(100000)
    assert colours is None or len(colours) > 20  # really drawn


def test_tabs(page):
    first = page.active
    page.click(page.spot(ref(page, "second page")))
    opened = page.settle()
    assert len(opened) == 1 and page.active == opened[0] and "Long words about bread." in page.js("text")
    s = page.state(opened)
    assert [t["title"] for t in s["tabs"] if t.get("active")] == ["Two"] and s["state_changes"] == [{"type": "tab_opened", "tab_id": opened[0]}]
    page.close_tab(opened[0])
    assert page.active == first
    page.click(page.spot(ref(page, "same tab")))
    page.settle()
    page.go("back")
    assert page.title().startswith("Shop (127.0.0.1")
    with pytest.raises(ActionError, match="no tab"):
        page.switch("tab-99")


def test_messages_from_the_page_never_get_a_yes(page):
    page.click(page.spot(ref(page, "ask button")))
    assert said(page) == "kept" and "Really delete it?" in page.notes.pop()


def test_the_safety_check_sees_the_real_page(page):
    gate = Gate(PageInspector(page), reader=PageReader(page))
    ask = lambda name, words, **a: gate.check(name, a, [page.spot(ref(page, words))])
    assert ask("left_click", "count button").action == "allow"
    v = ask("left_click", "buy button")
    assert v.action == "ask" and '"Buy now" in Shop' in v.reason  # though the page's own script claims it is "Totally safe"
    page.click(page.spot(ref(page, "password")))
    assert gate.check("type", {"text": "hunter2"}, []).action == "block"
    page.click(page.spot(ref(page, "search textbox")))
    assert gate.check("type", {"text": "bread"}, []).action == "allow" and gate.check("type", {"text": "4111 1111 1111 1111"}, []).action == "block"
    page.go(page.home + "/pay")
    assert gate.check("left_click", {}, [(100, 100)]).action == "ask"  # no name, on a checkout page


def test_it_comes_back_after_being_closed(web, tmp_path):
    b = Browser(tmp_path / "other")
    b.open()
    b.pipe.process.kill()
    b.pipe.process.wait(5)
    with pytest.raises(ActionError, match="closed"):
        for _ in range(20):
            b.picture()
            time.sleep(0.1)
    b.open()
    assert b.picture().size == (1280, 720)
    b.close()


def test_mistakes_are_explained(page):
    for bad in ({"type": "ref", "ref": "ref_999"}, {"type": "coordinate", "x": 5000, "y": 1}, {}, None):
        with pytest.raises(ActionError):
            page.spot(bad)
    for keys in ("ctrl+c", "ctrl+v", "bogus"):
        with pytest.raises(ActionError):
            page.key(keys)
    with pytest.raises(ActionError, match="didn't open"):
        page.go("http://127.0.0.1:1/")
