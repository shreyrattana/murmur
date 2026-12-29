"""Wires everything together: hotkey -> mic -> Whisper -> cleanup -> paste."""
import ctypes
import re
import os
import sys
import threading

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from . import actions, audio, cleanup, getting, system
from .agent import Agent
from . import explain
from .confirm import ConfirmCard
from .config import ICON_PATH, Settings, log
from .hotkeys import KINDS, HotkeyEngine, said
from .hub import Hub
from .look import make_icon
from .overlay import Overlay
from .store import Store
from .transcriber import Transcriber

IPC_NAME = "murmur-dictation-ipc"


class Controller(QObject):
    ui = Signal(str, str)
    status = Signal(str)
    confirm_req = Signal(str)
    notify = Signal(str, str)
    timer_req = Signal(float, str)
    board_req = Signal(str)
    history_changed = Signal()
    pilot_req = Signal(str)
    pilot_started = Signal()
    pilot_loaded = Signal()
    spent = Signal()

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.store = Store()
        self.recorder = audio.Recorder()
        self.transcriber = Transcriber(settings)
        self.polisher = cleanup.Polisher(settings)
        self.hotkeys = HotkeyEngine(settings)
        self.overlay = Overlay(self.recorder, settings)
        self.agent = Agent(settings, self.polisher)
        self.confirm_card = ConfirmCard()
        self._confirm_event = threading.Event()
        self._confirm_ok = False
        self._timers = []
        self.busy = False
        self.ctx = None
        self.whisper_status = "Loading speech model…"
        self.ai_status = "Checking Ollama…"

        h = self.hotkeys
        h.started.connect(self.on_start)
        h.finished.connect(self.on_finish)
        h.cancelled.connect(self.on_cancel)
        h.locked.connect(self.on_locked)
        h.command_armed.connect(self.overlay.set_command)
        h.paste_last.connect(self.on_paste_last)
        self.ui.connect(self.on_ui)
        self.confirm_req.connect(self._show_confirm)
        self.timer_req.connect(self._start_timer)
        self.board = None
        self.board_req.connect(self._show_board)
        self.pilot = None
        self._pilot_ready = threading.Event()
        self.pilot_loaded.connect(self._get_pilot)
        self.mode = "dictate"
        self.pilot_req.connect(self._tell_pilot)

    # ------------------------------------------------------------ background setup
    def boot(self):
        audio.ensure_sounds()
        self.hotkeys.install()
        threading.Thread(target=self._load_big_things, daemon=True).start()
        threading.Thread(target=self._load_ai, daemon=True).start()
        threading.Thread(target=lambda: actions.load_apps(refresh=True), daemon=True).start()

    def make_board(self):
        """Create the explainer board early (in the UI thread) so its page is ready when needed."""
        if self.board is None:
            try:
                from .board import Board
                self.board = Board(self.settings)
            except Exception:
                log.exception("explainer board unavailable")

    def try_voice(self):
        from .voice import SAMPLE
        self.make_board()
        if self.board:
            self.board.voice.say(SAMPLE)

    def _show_board(self, payload_json):
        import json as _json
        self.make_board()
        if self.board:
            self.overlay.idle()
            self.board.present(_json.loads(payload_json))

    def _load_big_things(self):
        # One after the other: both pull in the same libraries, and Python can trip over loading them twice at once.
        try:
            import pilot.app  # noqa: F401
        except Exception:
            log.exception("PC Pilot unavailable")
        self._pilot_ready.set()
        self.pilot_loaded.emit()
        if self.settings["setup_done"]:  # otherwise the guided setup asks which model to get first
            self._load_whisper()

    def _load_whisper(self):
        def st(msg):
            self.whisper_status = msg
            self._emit_status()
        self._pilot_ready.wait(60)
        name, done = self.settings["whisper_model"], threading.Event()

        def watch():
            while not done.wait(1):
                st(f"Downloading the speech model, {getting.speech_progress(name):.0%}")
        watcher = None if getting.speech_installed(name) else threading.Thread(target=watch, daemon=True)
        if watcher:
            watcher.start()
        said_last = []
        self.transcriber.load(lambda msg: (said_last.append(msg), st(msg)))
        done.set()
        if watcher:
            watcher.join()
            st(said_last[-1])

    def _load_ai(self):
        self.ai_status = "Starting AI cleanup…"
        self._emit_status()
        self.polisher.ensure()
        self.ai_status = "Cleanup: " + self.polisher.status
        self._emit_status()

    def _emit_status(self):
        self.status.emit(f"{self.whisper_status}\n{self.ai_status}")

    def on_setting(self, key):
        if key in KINDS:
            self.hotkeys.reload()
        elif key in ("whisper_model", "device"):
            threading.Thread(target=self._load_whisper, daemon=True).start()
        elif key in ("ai_cleanup", "ollama_model", "ollama_keep_alive"):
            threading.Thread(target=self._load_ai, daemon=True).start()
        elif key == "launch_at_startup":
            try:
                system.set_launch_at_startup(self.settings["launch_at_startup"])
            except Exception:
                log.exception("startup toggle")
        elif key == "show_idle_bar":
            self.overlay.refresh_idle()

    # ------------------------------------------------------------ hotkey events
    def _sound(self, name):
        if self.settings["sounds"]:
            audio.play(name)

    def on_start(self, mode):
        if self.busy:
            self.hotkeys.reset()
            self.overlay.flash("Still finishing the last one…", 1.2)
            return
        self.ctx = system.foreground_context()
        log.info("hotkey down -> listening (category=%s)", self.ctx["category"])
        try:
            self.recorder.start(self.settings["mic_device"])
        except Exception as e:
            log.exception("mic")
            self.hotkeys.reset()
            self._sound("error")
            self.overlay.flash("Microphone not available")
            return
        self._sound("start")
        self.mode = mode
        p = self._get_pilot() if mode == "pilot" else None
        p.listening(self._levels) if p else self.overlay.listening(mode)

    def on_locked(self):
        self._sound("lock")
        if self.mode == "pilot" and self.pilot:
            self.pilot.listening(self._levels, hands_free=True)
        else:
            self.overlay.set_hands_free()

    def on_cancel(self, silent):
        log.info("cancelled (silent=%s)", silent)
        self.recorder.stop()
        if self.mode == "pilot" and self.pilot:
            self.pilot.quiet()
        elif silent:
            self.overlay.idle()
        else:
            self.overlay.flash("Cancelled", 1.0)

    def on_finish(self, mode):
        if not self.recorder.active:
            return
        pcm = self.recorder.stop()
        seconds = len(pcm) / audio.SR
        log.info("hotkey up -> %.2fs of audio (mode=%s)", seconds, mode)
        on_orb = mode == "pilot" and self.pilot is not None
        if seconds < 0.4:
            self.pilot.quiet() if on_orb else self.overlay.idle()
            return
        self._sound("stop")
        self.pilot.hearing() if on_orb else self.overlay.processing()
        self.busy = True
        threading.Thread(target=self._work, args=(pcm, seconds, mode, self.ctx), daemon=True).start()

    def _work(self, pcm, seconds, mode, ctx):
        ctx = ctx or {"app": "", "category": "other"}
        command = mode == "command"
        try:
            if not self.transcriber.ready.is_set():
                self.ui.emit("flash_keep", "Loading speech model…")
            vocab = self.settings["dictionary"]
            if mode in ("agent", "pilot"):  # commands are full of app names
                from pilot.words import pick_known
                vocab = pick_known([a["name"] for a in actions.load_apps()]) + vocab
            tr = self.transcriber.transcribe(pcm, vocab)
            if mode == "pilot":
                system.wait_modifiers_released()  # or its clicks would become Alt + clicks
                self.pilot_req.emit(tr["text"])
                self.ui.emit("idle", "")
                return
            if not tr["text"]:
                self.ui.emit("flash", "Didn't catch that")
                return
            system.wait_modifiers_released()
            if mode == "agent":
                self._run_agent(tr["text"], ctx, seconds)
                return
            if command:
                if not self.polisher.available:
                    self.ui.emit("flash", "Commands need Ollama running")
                    return
                selection = system.copy_selection()
                out = self.polisher.command(tr["text"], selection)
                if not out:
                    self.ui.emit("flash", "No result")
                    return
                system.paste_text(out)
                self.store.add(ctx["app"], ctx["category"], tr["text"], out, cleanup.word_count(out),
                               seconds, True, kind="command")
            else:
                text, used_ai = cleanup.process(tr, self.settings, self.polisher, ctx["category"])
                if not text.strip():
                    self.ui.emit("flash", "Didn't catch that")
                    return
                to_paste = text + (" " if self.settings["trailing_space"] and not text.endswith("\n") else "")
                system.paste_text(to_paste)
                self.store.add(ctx["app"], ctx["category"], tr["text"], text,
                               cleanup.word_count(tr["text"]), seconds, used_ai)
                log.info("dictated %.1fs, %d words (ai=%s)", seconds, cleanup.word_count(text), used_ai)
            self.ui.emit("idle", "")
        except Exception as e:
            log.exception("dictation failed")
            self.ui.emit("error", str(e)[:60])
            if mode == "pilot":
                self.pilot_req.emit("")
        finally:
            self.busy = False
            self.history_changed.emit()

    # ------------------------------------------------------------ PC Pilot (sees and controls the screen with Claude)
    def _get_pilot(self):
        if self.pilot is None:
            self._pilot_ready.wait(15)
            try:
                from pilot.app import Pilot
                from pilot.config import Settings as PilotSettings
                from pilot.ledger import Ledger
                self.pilot = Pilot(PilotSettings.load(), Ledger(), get_board=self._lesson_board,
                                   talk_keys=lambda: said(self.settings["pilot_hotkey"]))
                self.pilot.task_started.connect(self.pilot_started)
                self.pilot.settings_saved.connect(self.spent)  # the limit shown on the home page may be a new one
                self.pilot.bridge.logged.connect(lambda kind, _: self.spent.emit() if kind == "cost" else None)
                self.hotkeys.esc_tap.connect(self.pilot.esc)
            except Exception:
                log.exception("PC Pilot unavailable")
        if self.pilot is None:
            self.on_ui("error", "")
        return self.pilot

    # what the guided setup and the Settings page need to know about PC Pilot
    @staticmethod
    def has_key(service=""):
        from pilot.keystore import load_key
        return bool(load_key(service))

    def can_pilot(self):
        """Is PC Pilot ready to use, whichever company's model does the quick jobs?"""
        from pilot.others import split
        service = split(self.pilot_settings().models["quick"])[0]
        return service in ("ollama", "custom") or self.has_key(service)

    @staticmethod
    def save_key(key, service=""):
        from pilot.keystore import save_key
        save_key(key, service)

    @staticmethod
    def delete_key(service=""):
        from pilot.keystore import delete_key
        delete_key(service)

    def pilot_settings(self):
        from pilot.config import Settings as PilotSettings
        return self.pilot.settings if self.pilot else PilotSettings.load()

    def month_cap(self):
        return self.pilot_settings().month_cap

    def spending(self):
        """What PC Pilot has spent, or None for someone who doesn't use it."""
        from pilot.ledger import Ledger
        s = Ledger().summary()
        return {**s, "cap": self.month_cap()} if s["models"] or self.can_pilot() else None

    @staticmethod
    def jobs():
        from pilot.ledger import Ledger
        return Ledger().jobs()

    @staticmethod
    def forget_jobs():
        from pilot.ledger import Ledger
        Ledger().forget_tasks()

    def limits_changed(self):
        """Keep PC Pilot's own window in step."""
        if self.pilot:
            self.pilot.panel.refresh()

    def set_month_cap(self, dollars):
        s = self.pilot_settings()
        s.month_cap = dollars
        s.save()

    def dictate_hands_free(self):
        if not self.busy:
            self.hotkeys.start_hands_free()

    def _lesson_board(self):
        self.make_board()
        return self.board

    def ask_pilot(self):
        if p := self._get_pilot():
            p.ask_by_typing()

    def show_pilot_panel(self):
        if p := self._get_pilot():
            p.panel.open()

    def _tell_pilot(self, text):
        if p := self._get_pilot():
            log.info("pc pilot: %s", p.heard(text))

    def pilot_busy(self):
        return self.pilot is not None and self.pilot.worker is not None

    def _levels(self):
        return self.recorder.levels

    # ------------------------------------------------------------ agent
    def _run_agent(self, request, ctx, seconds):
        if not self.polisher.available:
            self.ui.emit("flash", "The assistant needs Ollama running")
            return
        self.ui.emit("flash_keep", "Thinking…")
        selection = None
        if re.search(r"(?i)\b(explain|solve|what does|what is|summar|answer|teach|mean)", request) and \
                re.search(r"(?i)\b(explain|solve|answer|do) (this|that|these)\b|\b(this|that) (question|problem|part)\b|\b(selected|highlighted)\b", request) and \
                len(request.split()) < 25 and \
                (ctx.get("app") or "").lower() not in ("windowsterminal", "cmd", "powershell", "conhost", "pwsh"):
            if ctx.get("hwnd"):
                actions.focus_hwnd(ctx["hwnd"])
            selection = system.copy_selection()
            if selection and len(selection.strip()) < 20:
                selection = None   # a stray word or two, not a question
            if selection:
                log.info("using selected text (%d chars)", len(selection))
        plan_ctx = dict(ctx)
        if selection:
            plan_ctx["title"] = (ctx.get("title") or "") + " | selected text: " + selection[:300]
        steps, reply = self.agent.plan(request, plan_ctx)
        if not steps:
            self.ui.emit("flash", "Not sure how to do that")
            return

        def say(text):
            if len(text) <= 42:
                self.ui.emit("flash_long", text)
            else:
                self.ui.emit("flash", "Answer in your notifications")
                self.notify.emit("Murmur", text)

        def do_explain(topic):
            import json as _json
            q = request if not topic or "selected" in topic.lower() else request
            payload = explain.build(q, selection, self.settings, self.polisher.url,
                                    progress=lambda t: self.ui.emit("flash_keep", t))
            if payload.get("mode") == "none":
                self.ui.emit("flash_long", "Couldn't work that one out")
                self.notify.emit("Murmur", payload.get("message", ""))
                return
            self.board_req.emit(_json.dumps(payload))

        hooks = {
            "explain": do_explain,
            "progress": lambda t: self.ui.emit("flash_keep", t),
            "say": say,
            "timer": lambda m, label: self.timer_req.emit(m, label),
            "confirm": self._confirm_blocking,
        }
        try:
            done, finished = self.agent.run(steps, ctx, hooks)
        except actions.ActionError as e:
            self._sound("error")
            self.ui.emit("flash_long", str(e))
            self.store.add(ctx["app"], ctx["category"], request, f"{request}\n→ {e}", 0, seconds, True, kind="agent")
            return
        said_only = all(st["tool"] in ("say", "explain") for st in steps)
        if not said_only:
            msg = done[-1] if (not finished and done) else (reply or (done[-1] if done else "Done"))
            self.ui.emit("flash_long", msg)
        summary = "; ".join(done) if done else reply
        self.store.add(ctx["app"], ctx["category"], request, f"{request}\n→ {summary}", 0, seconds, True,
                       kind="agent")

    def _confirm_blocking(self, text):
        self._confirm_event.clear()
        self.ui.emit("flash_keep", "Waiting for your OK…")
        self.confirm_req.emit(text)
        self._confirm_event.wait(timeout=120)
        return self._confirm_ok

    def _show_confirm(self, text):
        def done(ok):
            self._confirm_ok = ok
            self._confirm_event.set()
        self._confirm_ok = False
        self.confirm_card.ask(text, done)

    def _start_timer(self, minutes, label):
        t = QTimer(self)
        t.setSingleShot(True)

        def fire():
            self._sound("lock")
            QTimer.singleShot(700, lambda: self._sound("lock"))
            self.overlay.flash(f"{label}: time's up", 6)
            self.notify.emit("Timer done", f"{label} — {minutes:g} minute timer is up")
            self._timers.remove(t)
        t.timeout.connect(fire)
        t.start(int(minutes * 60 * 1000))
        self._timers.append(t)

    def on_ui(self, kind, text):
        if kind == "idle":
            self.overlay.idle()
        elif kind == "flash":
            self.overlay.flash(text)
        elif kind == "flash_keep":
            self.overlay.flash(text, 60)
        elif kind == "flash_long":
            self.overlay.flash(text, 3.2)
        elif kind == "error":
            self._sound("error")
            self.overlay.flash("Something went wrong — see log", 2.5)

    def on_paste_last(self):
        text = self.store.last_text()
        if not text:
            return

        def go():
            system.wait_modifiers_released()
            system.paste_text(text)
        threading.Thread(target=go, daemon=True).start()


def run():
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Murmur.Dictation")
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Murmur")

    # one copy only: a second launch just opens the window of the first
    sock = QLocalSocket()
    sock.connectToServer(IPC_NAME)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(IPC_NAME)
    server = QLocalServer()
    server.listen(IPC_NAME)

    if not os.path.exists(ICON_PATH):
        make_icon().save(ICON_PATH, "ICO")
    icon = QIcon(make_icon())
    app.setWindowIcon(icon)

    settings = Settings()
    ctl = Controller(settings)
    hub = Hub(settings, ctl.store, ctl)
    hub.settings_changed.connect(ctl.on_setting)
    ctl.status.connect(hub.set_status)
    ctl.notify.connect(lambda title, msg: tray.showMessage(title, msg, icon, 15000))
    ctl.history_changed.connect(lambda: hub.refresh() if hub.isVisible() else None)
    ctl.spent.connect(hub.show_spending)
    setup = []  # the open setup window, if there is one

    def run_setup():
        if not setup:
            from .welcome import Setup
            w = Setup(settings, ctl)
            w.changed.connect(ctl.on_setting)
            w.finished.connect(setup_closed)
            setup.append(w)
        setup[0].showNormal()
        setup[0].raise_()
        setup[0].activateWindow()

    def setup_closed():
        QTimer.singleShot(0, setup.clear)
        hub.reload()
        name_tray()
        show_hub()
    ctl.run_setup = run_setup
    # PC Pilot can't click Murmur's own windows, so get this one out of its way.
    ctl.pilot_started.connect(lambda: hub.showMinimized() if hub.isVisible() else None)

    def show_hub():
        hub.refresh()
        hub.showNormal()
        hub.raise_()
        hub.activateWindow()

    def on_ipc():
        c = server.nextPendingConnection()
        if c:
            c.readyRead.connect(lambda: run_setup() if setup else show_hub())
    server.newConnection.connect(on_ipc)

    tray = QSystemTrayIcon(icon)

    def name_tray():
        tray.setToolTip(f"Murmur: hold {said(settings['hotkey'])} to dictate")
    name_tray()
    hub.settings_changed.connect(lambda key: name_tray() if key == "hotkey" else None)
    menu = QMenu()
    a_open = QAction("Open Murmur")
    a_open.triggered.connect(show_hub)
    a_pilot = QAction("Ask PC Pilot…")
    a_pilot.triggered.connect(ctl.ask_pilot)
    a_panel = QAction("PC Pilot activity and settings")
    a_panel.triggered.connect(ctl.show_pilot_panel)
    a_last = QAction("Paste last dictation")
    a_last.triggered.connect(ctl.on_paste_last)
    a_pause = QAction("Pause dictation")
    a_pause.setCheckable(True)
    a_pause.toggled.connect(lambda v: setattr(ctl.hotkeys, "enabled", not v))
    a_quit = QAction("Quit Murmur")
    a_quit.triggered.connect(app.quit)
    a_restart = QAction("Restart Murmur")

    def restart():
        import subprocess
        update_timer.stop()  # closing takes a moment, and one restart is enough
        if ctl.pilot:
            ctl.pilot.shutdown()
        ctl.hotkeys.uninstall()
        server.close()
        QLocalServer.removeServer(IPC_NAME)
        exe, script = system.launch_command()
        subprocess.Popen([exe, script, "--background"], cwd=os.path.dirname(script))
        app.quit()
    a_restart.triggered.connect(restart)

    # Reload automatically when Murmur's own files change, as soon as nothing is in progress.
    import glob as _glob
    import time as _time
    code_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    started = _time.time()

    def newest_code():
        files = _glob.glob(os.path.join(code_root, "app", "*.py")) + _glob.glob(os.path.join(code_root, "web", "*.*")) + \
            _glob.glob(os.path.join(code_root, "pilot", "*.py")) + \
            [os.path.join(code_root, "Murmur.pyw")]
        return max((os.path.getmtime(f) for f in files if os.path.exists(f)), default=0)

    def check_for_update():
        if newest_code() <= started:
            return
        board_open = setup or (ctl.board is not None and ctl.board.isVisible())
        if ctl.busy or ctl.pilot_busy() or ctl.recorder.active or board_open or ctl.hotkeys.state != "idle":
            return
        log.info("code changed on disk, restarting to load it")
        restart()
    update_timer = QTimer()
    update_timer.timeout.connect(check_for_update)
    update_timer.start(5000)
    for a in (a_open, a_pilot, a_panel, a_last, a_pause):
        menu.addAction(a)
    menu.addSeparator()
    menu.addAction(a_restart)
    menu.addAction(a_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: show_hub() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
    tray.show()

    ctl.boot()
    QTimer.singleShot(4000, ctl.make_board)
    system.ensure_start_menu_shortcut()
    if not settings["setup_done"]:
        run_setup()
    elif "--background" not in sys.argv:
        show_hub()
    app.aboutToQuit.connect(ctl.hotkeys.uninstall)
    app.aboutToQuit.connect(lambda: ctl.pilot and ctl.pilot.shutdown())
    code = app.exec()
    return code
