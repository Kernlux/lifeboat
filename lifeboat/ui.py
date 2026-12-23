"""Lifeboat for Omarchy — the window (GTK4 + libadwaita, both ship with Omarchy)."""
import os
import socket
import tempfile
import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk  # noqa: E402

from . import core, gdrive, hypr, legal  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
if not DATA.exists():
    DATA = Path("/usr/share/lifeboat/data")

CSS = """
window { font-family: "Inter", "Adwaita Sans", "Cantarell", sans-serif; }
/* Night-sea glass, fully solid: the glow behind the cards is painted, never the desktop. */
window.lifeboat { color: #eef4ff; --accent-bg-color: #ff6a3d; --accent-color: #ff9a76;
  background-color: #0b1a3a;
  background-image:
    radial-gradient(circle at 92% 4%, rgba(255,196,120,.20), rgba(255,196,120,0) 38%),
    radial-gradient(circle at 4% 46%, rgba(64,132,255,.34), rgba(64,132,255,0) 52%),
    radial-gradient(circle at 100% 74%, rgba(28,196,214,.34), rgba(28,196,214,0) 55%),
    radial-gradient(circle at 20% 104%, rgba(70,150,255,.30), rgba(70,150,255,0) 42%),
    linear-gradient(160deg, #12295a, #0a1734 60%, #0b1c3c); }
window.lifeboat headerbar, window.lifeboat toolbarview > .top-bar, window.lifeboat toolbarview > .bottom-bar,
window.lifeboat viewswitcherbar, window.lifeboat viewswitcherbar > actionbar > revealer > box { background: transparent; box-shadow: none; border: none; }
window.lifeboat list.boxed-list { border-radius: 20px;
  background-color: transparent;
  background-image: linear-gradient(165deg, rgba(255,255,255,.15), rgba(255,255,255,.055) 45%, rgba(255,255,255,.08));
  border: 1px solid rgba(255,255,255,.17);
  box-shadow: inset 0 1px 0 rgba(255,255,255,.28), 0 16px 34px rgba(0,5,20,.34); }
window.lifeboat list.boxed-list > row { background-color: transparent; border-bottom: 1px solid rgba(255,255,255,.08); }
window.lifeboat list.boxed-list > row:last-child { border-bottom: none; }
window.lifeboat list.boxed-list > row:hover { background-color: rgba(255,255,255,.06); }
window.lifeboat row .subtitle, window.lifeboat preferencesgroup .description { color: #cfdcf5; opacity: 1; }
window.lifeboat row button, window.lifeboat headerbar button.circular { background-color: rgba(255,255,255,.11); border: 1px solid rgba(255,255,255,.17); }
window.lifeboat row button:hover, window.lifeboat headerbar button.circular:hover { background-color: rgba(255,255,255,.22); }
window.lifeboat viewswitcherbar > actionbar > revealer > box { margin: 0 14px 12px; border-radius: 18px;
  background-image: linear-gradient(165deg, rgba(255,255,255,.17), rgba(255,255,255,.07));
  border: 1px solid rgba(255,255,255,.17); box-shadow: inset 0 1px 0 rgba(255,255,255,.28); }
window.lifeboat viewswitcher button { color: #eef4ff; }
window.lifeboat viewswitcher button:checked { background-color: rgba(120,170,255,.30); color: #fff; }
window.lifeboat dialog sheet { background-color: #10254f;
  background-image: linear-gradient(160deg, #1a3568, #0c1b3c); border: 1px solid rgba(255,255,255,.17); }
window.lifeboat headerbar button.circular { min-width: 28px; min-height: 28px; padding: 0; -gtk-icon-size: 14px; }
.hero { padding: 28px 30px; border-radius: 22px; color: #fff; background-color: #0b1730;
  background-image: url("file://HERO"); background-size: auto 100%; background-position: right center; background-repeat: no-repeat;
  border: 1px solid rgba(255,255,255,.20);
  box-shadow: 0 18px 40px rgba(0, 5, 20, .45), inset 0 1px 0 rgba(255,255,255,.30); }
.hero.narrow { background-image: none; }
.hero-title { font-size: 30px; font-weight: 800; letter-spacing: -.5px; color: #fff; text-shadow: 0 2px 14px rgba(0,0,0,.5); }
.hero-sub { color: rgba(255,255,255,.88); font-size: 14px; text-shadow: 0 1px 8px rgba(0,0,0,.6); }
.pill { padding: 5px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; letter-spacing: .3px; }
.pill-ok { background: rgba(158,206,106,.22); color: #c8f29a; border: 1px solid rgba(158,206,106,.55); }
.pill-warn { background: rgba(255,170,60,.22); color: #ffd48a; border: 1px solid rgba(255,170,60,.55); }
.big { padding: 12px 26px; font-weight: 800; font-size: 15px; border-radius: 14px;
  background: linear-gradient(135deg, #ff7a45, #ff4d2e); color: #fff; border: none;
  box-shadow: 0 8px 20px rgba(255, 90, 50, .35); }
.big:hover { background: linear-gradient(135deg, #ff8a5a, #ff5d3e); }
.big:disabled { opacity: .55; }
.glass { background: rgba(255,255,255,.10); color: #fff; border: 1px solid rgba(255,255,255,.22); border-radius: 12px; font-weight: 700; }
.glass:hover { background: rgba(255,255,255,.18); }
.tile { min-width: 38px; min-height: 38px; border-radius: 11px; color: #fff; -gtk-icon-size: 20px; }
.t-hermes { background: linear-gradient(135deg, #7aa2f7, #4b6fd6); }
.t-desktop { background: linear-gradient(135deg, #bb9af7, #8b5cf6); }
.t-shell { background: linear-gradient(135deg, #9ece6a, #4caf50); }
.t-ssh { background: linear-gradient(135deg, #e0af68, #d97706); }
.t-packages { background: linear-gradient(135deg, #2ac3de, #0891b2); }
.t-extra { background: linear-gradient(135deg, #f7768e, #db2777); }
.t-drive { background: linear-gradient(135deg, #fbbc05, #34a853); }
.t-local { background: linear-gradient(135deg, #8e8e93, #5a5a60); }
.t-clock { background: linear-gradient(135deg, #ff9f0a, #ff6a00); }
.t-shield { background: linear-gradient(135deg, #30d158, #0a84ff); }
.t-info { background: linear-gradient(135deg, #64d2ff, #0a84ff); }
.t-restore { background: linear-gradient(135deg, #ff7a45, #ff4d2e); }
.muted { opacity: .65; }
.mono { font-family: "JetBrainsMono Nerd Font", "Adwaita Mono", monospace; }
.section-title { font-weight: 800; font-size: 13px; letter-spacing: 1px; opacity: .55; margin-top: 6px; }
progressbar.hero-progress trough { background: rgba(255,255,255,.18); min-height: 10px; border-radius: 999px; }
progressbar.hero-progress progress { background: linear-gradient(90deg, #9ece6a, #2ac3de); min-height: 10px; border-radius: 999px; }
progressbar.hero-progress text { color: #fff; font-weight: 600; }
.legal { font-size: 13px; }
""".replace("HERO", str(DATA / "hero-boat.jpg"))


def ui(fn):
    """Run fn on the GTK thread."""
    GLib.idle_add(lambda: (fn(), False)[1])


ICON_FOR = {"hermes": "face-smile-symbolic", "desktop": "video-display-symbolic", "shell": "utilities-terminal-symbolic",
            "ssh": "dialog-password-symbolic", "packages": "package-x-generic-symbolic"}


KINDS = ["off", "daily", "weekly"]


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title=core.APP_NAME, default_width=820, default_height=720)
        self.add_css_class("lifeboat")
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)  # light text on dark glass
        self.cfg = core.load_config()
        self.busy = False

        tb = Adw.ToolbarView()
        # Omarchy turns GTK's window buttons off, so Lifeboat brings its own.
        hdr = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        for icon, tip, fn in (("window-close-symbolic", "Close", self.close),
                              ("window-maximize-symbolic", "Maximize or restore", self._toggle_size),
                              ("window-minimize-symbolic", "Minimize", self._minimize)):
            b = Gtk.Button(icon_name=icon, tooltip_text=tip, valign=Gtk.Align.CENTER)
            b.add_css_class("circular")
            b.connect("clicked", lambda _b, f=fn: f())
            hdr.pack_end(b)
        self.menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        menu = Gio.Menu()
        menu.append("Open backup folder", "app.open-folder")
        menu.append("Show log", "app.log")
        menu.append("About Lifeboat", "app.about")
        self.menu_btn.set_menu_model(menu)
        hdr.pack_end(self.menu_btn)
        tb.add_top_bar(hdr)

        self.stack = Adw.ViewStack()
        switcher = Adw.ViewSwitcherBar(stack=self.stack, reveal=True)
        tb.add_bottom_bar(switcher)
        self.toast = Adw.ToastOverlay(child=self.stack)
        tb.set_content(self.toast)
        self.set_content(tb)

        self.stack.add_titled_with_icon(self._page_backup(), "backup", "Back up", "folder-download-symbolic")
        self.stack.add_titled_with_icon(self._page_restore(), "restore", "Restore & clone", "document-revert-symbolic")
        self.stack.add_titled_with_icon(self._page_settings(), "settings", "Settings", "emblem-system-symbolic")

        css = Gtk.CssProvider()
        css.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(self.get_display(), css, 800)
        # Too narrow for text and boat side by side: drop the art, never overlap.
        self.set_size_request(360, 400)
        bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720px"))
        bp.connect("apply", lambda *_: self.hero.add_css_class("narrow"))
        bp.connect("unapply", lambda *_: self.hero.remove_css_class("narrow"))
        self.add_breakpoint(bp)
        self._refresh_status()
        self._pulse_id = None
        if not self.cfg.get("accepted_terms"):
            GLib.timeout_add(300, self._show_terms)

    def _show_terms(self):
        d = Adw.AlertDialog(heading=legal.DISCLAIMER_TITLE, body=legal.DISCLAIMER, body_use_markup=False)
        d.add_css_class("legal")
        d.add_response("quit", "Quit")
        d.add_response("ok", "I understand, continue")
        d.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("ok")
        d.set_close_response("quit")

        def on(dlg, r):
            if r == "ok":
                self._set("accepted_terms", core.VERSION)
            else:
                self.get_application().quit()
        d.connect("response", on)
        d.present(self)
        return False

    # ---------------------------------------------------------------- window
    def place(self, tries=20):
        """Once Hyprland has the window: show it here, as a normal-sized window."""
        w = hypr.window()
        if w:
            hypr.bring_back(w)
            hypr.hide_titlebar(w)
            if w["fullscreen"]:  # inherited from a maximized window on this workspace
                hypr.toggle_maximized(w)
            # Hyprland is still settling a window this new, so set the spot once more after.
            hypr.float_window(w)
            GLib.timeout_add(250, lambda: (hypr.float_window(w), False)[1])
        elif tries and hypr.active():
            GLib.timeout_add(100, lambda: (self.place(tries - 1), False)[1])

    def _minimize(self):
        w = hypr.window()
        if not (w and hypr.minimize(w)):
            self.minimize()

    def _toggle_size(self):
        w = hypr.window()
        if w and (w["fullscreen"] or w["floating"]):
            hypr.toggle_maximized(w)
            if w["fullscreen"]:
                hypr.float_window(w)  # always come back to a normal size
        elif w:
            hypr.float_window(w)  # filling a tile: come loose at a normal size
        elif self.is_maximized():
            self.unmaximize()
        else:
            self.maximize()

    # ---------------------------------------------------------------- helpers
    def tile(self, kind, icon):
        img = Gtk.Image.new_from_icon_name(icon)
        img.add_css_class("tile")
        img.add_css_class(f"t-{kind}")
        img.set_valign(Gtk.Align.CENTER)
        return img

    def say(self, msg):
        ui(lambda: self.toast.add_toast(Adw.Toast(title=msg, timeout=4)))

    def page(self, *children):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18, margin_top=18, margin_bottom=18,
                      margin_start=24, margin_end=24)
        for c in children:
            box.append(c)
        sc = Gtk.ScrolledWindow(child=Adw.Clamp(child=box, maximum_size=860), vexpand=True)
        return sc

    def ask_passphrase(self, title, confirm, cb, remember=None, ok_label="Continue", cancel=None):
        """Dialog: passphrase (+ repeat when confirm). cb(passphrase, remember).
        It can't be accepted until the passphrase is usable, and says what is missing.
        remember=True: always remembered, so the choice isn't offered."""
        saved = core.saved_passphrase()
        if saved and not confirm:
            cb(saved, True)
            return
        d = Adw.AlertDialog(heading=title,
                            body=("Make up a passphrase, at least 8 characters. It locks your backup: nobody — not Google, not us — "
                                  "can open it without it. Write it down. If you lose it, the backup can't be opened." if confirm else
                                  "Enter the passphrase this backup was made with."))
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        e1 = Gtk.PasswordEntry(show_peek_icon=True, placeholder_text="Passphrase", activates_default=True)
        box.append(e1)
        e2 = None
        if confirm:
            e2 = Gtk.PasswordEntry(show_peek_icon=True, placeholder_text="Type it again", activates_default=True)
            box.append(e2)
        hint = Gtk.Label(xalign=0, wrap=True)
        box.append(hint)
        chk = Gtk.CheckButton(label="Remember on this computer (needed for automatic backups)",
                              active=remember or self.cfg.get("remember_pass", False), visible=remember is None)
        box.append(chk)
        d.set_extra_child(box)
        d.add_response("cancel", "Cancel")
        d.add_response("ok", ok_label)
        d.set_response_appearance("ok", Adw.ResponseAppearance.SUGGESTED)
        d.set_default_response("ok")

        def check(*_):
            n = len(e1.get_text())
            if n < 8:
                msg = f"{8 - n} more character{'s' if n != 7 else ''} needed"
            elif e2 is not None and e2.get_text() != e1.get_text():
                msg = "Now type it again below" if not e2.get_text() else "The two don't match yet"
            else:
                msg = ""
            hint.set_text(msg or "✓  Ready")
            d.set_response_enabled("ok", not msg)
        for en in (e1, e2):
            if en is not None:
                en.connect("changed", check)
        check()

        def on(_dlg, resp):
            if resp == "ok":
                cb(e1.get_text(), chk.get_active())
            elif cancel:
                cancel()
        d.connect("response", on)
        self._pass_fields = (e1, e2)
        d.present(self)

    def confirm(self, heading, body, ok_label, cb, destructive=True):
        d = Adw.AlertDialog(heading=heading, body=body)
        d.add_response("cancel", "Cancel")
        d.add_response("ok", ok_label)
        d.set_response_appearance("ok", Adw.ResponseAppearance.DESTRUCTIVE if destructive else Adw.ResponseAppearance.SUGGESTED)
        d.connect("response", lambda dlg, r: cb() if r == "ok" else None)
        d.present(self)

    def run_bg(self, fn):
        if self.busy:
            self.say("Lifeboat is busy")
            return
        self.busy = True

        def start():
            self.progress.set_visible(True)
            self.backup_btn.set_sensitive(False)
            if self._pulse_id is None:
                self._pulse_id = GLib.timeout_add(120, lambda: (self.progress.pulse() if self._indeterminate else None, True)[1])
        self._indeterminate = True
        ui(start)

        def go():
            try:
                fn()
            except gdrive.NotSignedIn as e:
                self.say(str(e))
            except Exception as e:
                core.log(f"error: {e}")
                ui(lambda msg=str(e): self._show_error(msg))
            finally:
                self.busy = False

                def stop():
                    if self._pulse_id:
                        GLib.source_remove(self._pulse_id)
                        self._pulse_id = None
                    self.progress.set_visible(False)
                    self.backup_btn.set_sensitive(True)
                    self._refresh_status()
                ui(stop)
        threading.Thread(target=go, daemon=True).start()

    def _show_error(self, msg):
        d = Adw.AlertDialog(heading="Something went wrong", body=msg)
        d.add_response("ok", "OK")
        d.present(self)

    def set_progress(self, text, frac=None):
        def f():
            self.progress.set_text(text)
            self.progress.set_show_text(True)
            self._indeterminate = frac is None
            if frac is not None:
                self.progress.set_fraction(frac)
        ui(f)

    # ---------------------------------------------------------------- backup page
    def _page_backup(self):
        hero = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        hero.add_css_class("hero")
        # Text stays in the left column; the boat art fills the right side of the card.
        t = Gtk.Label(label="Lifeboat", xalign=0)
        t.add_css_class("hero-title")
        s = Gtk.Label(label="Your whole Omarchy, saved in one file\nand locked with your passphrase.", xalign=0)
        s.add_css_class("hero-sub")
        hero.append(t)
        hero.append(s)
        hero.set_size_request(-1, 236)
        self.hero = hero

        self.status_pill = Gtk.Label(halign=Gtk.Align.START, margin_top=12)
        self.status_pill.add_css_class("pill")
        hero.append(self.status_pill)

        row = Gtk.Box(spacing=12, margin_top=14)
        self.backup_btn = Gtk.Button(label="Back up now")
        self.backup_btn.add_css_class("big")
        self.backup_btn.connect("clicked", lambda *_: self.do_backup())
        row.append(self.backup_btn)
        self.progress = Gtk.ProgressBar(hexpand=True, valign=Gtk.Align.CENTER, visible=False)
        self.progress.add_css_class("hero-progress")
        row.append(self.progress)
        hero.append(row)

        # what's included
        grp = Adw.PreferencesGroup(title="What gets saved", description="Tick what to include. Sizes are after skipping caches and browser data.")
        self.item_rows = {}
        for it in core.ITEMS:
            r = Adw.SwitchRow(title=it["label"], subtitle=GLib.markup_escape_text(it["blurb"]))
            r.add_prefix(self.tile(it["id"], ICON_FOR.get(it["id"], "folder-symbolic")))
            r.set_active(self.cfg["items"].get(it["id"], it["default"]))
            r.connect("notify::active", self._on_item_toggled, it["id"])
            grp.add(r)
            self.item_rows[it["id"]] = r
        self.extra_row = Adw.ActionRow(title="Extra folders", subtitle=self._extra_text())
        self.extra_row.add_prefix(self.tile("extra", "folder-symbolic"))
        b = Gtk.Button(icon_name="list-add-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Add a folder")
        b.connect("clicked", self._add_extra)
        self.extra_row.add_suffix(b)
        if self.cfg.get("extra"):
            c = Gtk.Button(icon_name="edit-clear-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Remove all extra folders")
            c.connect("clicked", self._clear_extra)
            self.extra_row.add_suffix(c)
        grp.add(self.extra_row)
        threading.Thread(target=self._fill_sizes, daemon=True).start()

        # destinations
        dest = Adw.PreferencesGroup(title="Where it goes")
        self.drive_row = Adw.ActionRow(title="Google Drive", subtitle="Not signed in")
        self.drive_row.add_prefix(self.tile("drive", "weather-overcast-symbolic"))
        self.drive_switch = Gtk.Switch(valign=Gtk.Align.CENTER, active=self.cfg["drive"])
        self.drive_switch.connect("notify::active", lambda w, _: self._set("drive", w.get_active()))
        self.drive_btn = Gtk.Button(label="Sign in", valign=Gtk.Align.CENTER)
        self.drive_btn.connect("clicked", self._drive_btn)
        self.drive_row.add_suffix(self.drive_btn)
        self.drive_row.add_suffix(self.drive_switch)
        dest.add(self.drive_row)
        self.local_row = Adw.ActionRow(title="This computer / external drive", subtitle=self._local_text())
        self.local_row.add_prefix(self.tile("local", "drive-harddisk-usb-symbolic"))
        self.local_switch = Gtk.Switch(valign=Gtk.Align.CENTER, active=self.cfg["local"])
        self.local_switch.connect("notify::active", lambda w, _: self._set("local", w.get_active()))
        lb = Gtk.Button(label="Choose drive", valign=Gtk.Align.CENTER)
        self.local_btn = lb
        lb.connect("clicked", self._pick_local_dir)
        self.local_row.add_suffix(lb)
        self.local_row.add_suffix(self.local_switch)
        dest.add(self.local_row)

        return self.page(hero, grp, dest, self._schedule_group())

    def _schedule_group(self):
        g = Adw.PreferencesGroup(title="When it runs")
        self.sched = Adw.ComboRow(title="Back up automatically", subtitle=self._sched_text(),
                                  model=Gtk.StringList.new(["Off", "Every day", "Every week"]))
        self.sched.add_prefix(self.tile("clock", "alarm-symbolic"))
        self.sched.set_selected(KINDS.index(self.cfg["schedule"]) if self.cfg["schedule"] in KINDS else 0)
        self.sched.connect("notify::selected", self._on_sched)
        g.add(self.sched)
        keep = Adw.SpinRow(title="Backups to keep", subtitle="Each one is a complete copy. The oldest is deleted when there are more.",
                           adjustment=Gtk.Adjustment(lower=1, upper=50, step_increment=1, value=self.cfg["keep"]))
        keep.add_prefix(self.tile("packages", "view-list-symbolic"))
        keep.connect("notify::value", lambda w, _: self._set("keep", int(w.get_value())))
        g.add(keep)
        return g

    def _sched_text(self):
        return {"daily": "Every night around midnight, or at the next start if the computer was off",
                "weekly": "Every Monday around midnight, or at the next start if the computer was off",
                }.get(self.cfg["schedule"], "Only when you press Back up now")

    def _extra_text(self):
        ex = self.cfg.get("extra", [])
        return ", ".join(ex) if ex else "Projects, documents, anything else you want (optional)"

    def _on_item_toggled(self, row, _p, iid):
        self.cfg["items"][iid] = row.get_active()
        core.save_config(self.cfg)

    def _fill_sizes(self):
        for it in core.ITEMS:
            if it["paths"]:
                sz = core.human(core.item_size(it))
                ui(lambda r=self.item_rows[it["id"]], s=sz, b=it["blurb"]: r.set_subtitle(f"{s} · {b}"))

    def _add_extra(self, *_):
        d = Gtk.FileDialog(title="Add a folder to every backup")
        def done(dlg, res):
            try:
                f = dlg.select_folder_finish(res)
            except GLib.Error:
                return
            p = f.get_path()
            if p and p not in self.cfg["extra"]:
                self.cfg["extra"].append(p)
                core.save_config(self.cfg)
                self.extra_row.set_subtitle(self._extra_text())
        d.select_folder(self, None, done)

    def _clear_extra(self, *_):
        self.cfg["extra"] = []
        core.save_config(self.cfg)
        self.extra_row.set_subtitle(self._extra_text())

    def _local_text(self):
        """Drive name and folder, e.g. "SSD_DATA  ·  /mnt/ssd/Lifeboat"."""
        path = self.cfg["local_dir"]
        on = [d for d in core.drives() if Path(path).is_relative_to(d["path"])]
        return f"{max(on, key=lambda d: len(d['path']))['name']}  ·  {path}" if on else path

    def _use_local_dir(self, path):
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
        except OSError as e:
            self._show_error(f"Could not create {path}: {e.strerror}")
            return False
        self._set("local_dir", str(path))
        self.local_row.set_subtitle(self._local_text())
        self.local_switch.set_active(True)
        self._fill_lists()
        return True

    def _pick_local_dir(self, *_):
        """Pick a drive from a list; Lifeboat makes the folder on it."""
        d = Adw.Dialog(title="Where should backups go?", content_width=560)
        name = Adw.EntryRow(title="New folder name", text="Lifeboat")
        fg = Adw.PreferencesGroup(description="Lifeboat creates this folder on the drive you pick.")
        fg.add(name)
        g = Adw.PreferencesGroup(title="Pick a drive")

        def use(drive):
            n = name.get_text().strip()
            if not n or "/" in n or n in (".", ".."):
                name.add_css_class("error")
                name.grab_focus()
                return
            if self._use_local_dir(Path(drive["path"]) / n):
                d.close()

        self.drive_rows = []
        for dr in core.drives():
            sub = f"{core.human(dr['free'])} free of {core.human(dr['size'])}  ·  {dr['kind']}"
            if dr["fs"] == "vfat":
                sub += "  ·  can't hold files over 4 GB"
            row = Adw.ActionRow(title=dr["name"], subtitle=sub, activatable=True, use_markup=False)
            row.add_prefix(self.tile("local", "computer-symbolic" if dr["kind"] == "Main drive" else
                                     "drive-removable-media-symbolic" if dr["kind"] == "USB drive" else
                                     "drive-harddisk-symbolic"))
            row.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
            row.connect("activated", lambda _r, x=dr: use(x))
            g.add(row)
            self.drive_rows.append(row)

        def browse(*_):
            fd = Gtk.FileDialog(title="Backup folder")
            def done(dlg, res):
                try:
                    f = dlg.select_folder_finish(res)
                except GLib.Error:
                    return
                if f.get_path() and self._use_local_dir(f.get_path()):
                    d.close()
            fd.select_folder(self, None, done)

        other = Adw.PreferencesGroup()
        o = Adw.ActionRow(title="Use a folder that already exists", activatable=True)
        o.add_suffix(Gtk.Image.new_from_icon_name("folder-open-symbolic"))
        o.connect("activated", browse)
        other.add(o)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20, margin_top=6, margin_bottom=24,
                      margin_start=22, margin_end=22)
        for w in (g, fg, other):
            box.append(w)
        view = Adw.ToolbarView()
        bar = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        close = Gtk.Button(icon_name="window-close-symbolic", tooltip_text="Close", valign=Gtk.Align.CENTER)
        close.add_css_class("circular")
        close.connect("clicked", lambda *_: d.close())
        bar.pack_end(close)
        view.add_top_bar(bar)
        view.set_content(Gtk.ScrolledWindow(child=box, propagate_natural_height=True, hscrollbar_policy=Gtk.PolicyType.NEVER))
        d.set_child(view)
        d.present(self)

    def _set(self, key, val):
        self.cfg[key] = val
        core.save_config(self.cfg)

    def _drive_btn(self, *_):
        if gdrive.signed_in():
            self.confirm("Sign out of Google?",
                         f"{gdrive.account_email() or 'This account'} is removed from Lifeboat on this computer. "
                         "Backups already on that Drive stay there, and your other computers stay signed in.",
                         "Sign out", self._sign_out)
        else:
            self._sign_in()

    def _sign_out(self):
        gdrive.sign_out()
        self.drive_switch.set_active(False)
        self._refresh_status()
        self._fill_lists()
        self.say("Signed out of Google")

    def _sign_in(self, *_):
        """Also used to switch: the old account stays until the new one is connected."""
        self.say("Opening your browser to sign in…")
        def go():
            self.set_progress("Finish signing in to Google in your browser…")
            email = gdrive.sign_in()
            self.say(f"Connected to {email}")
            ui(lambda: self.drive_switch.set_active(True))
            ui(self._refresh_status)
            ui(self._fill_lists)
        self.run_bg(go)

    def _refresh_status(self):
        st = core.load_state()
        last = st.get("last_backup")
        sched = self.cfg.get("schedule", "off")
        if last:
            txt = f"✓  Last backup {last.replace(core.SUFFIX, '').split('-', 1)[1][:16].replace('-', ' ', 2)}"
            if sched != "off":
                txt += f"   ·   automatic {sched}"
        else:
            txt = "No backup yet"
        self.status_pill.set_label(txt)
        self.status_pill.remove_css_class("pill-warn")
        self.status_pill.remove_css_class("pill-ok")
        self.status_pill.add_css_class("pill-ok" if last else "pill-warn")
        on = gdrive.signed_in()
        self.acc_switch.set_visible(on)
        self.acc_btn.set_label("Sign out" if on else "Sign in")
        self.acc_row.set_title((gdrive.account_email() or "Signed in") if on else "Not signed in")
        self.acc_row.set_subtitle("Google Drive backups from this computer go here" if on
                                  else "Only needed for backups to Google Drive")
        if on:
            self.drive_btn.set_label("Sign out")
            self.drive_row.set_subtitle(gdrive.account_email() or "Signed in")
            def q():
                try:
                    qq = gdrive.quota()
                    ui(lambda: self.drive_row.set_subtitle(
                        f"{qq['email']} · {core.human(qq['limit'] - qq['used'])} free of {core.human(qq['limit'])}"))
                except Exception:
                    pass
            threading.Thread(target=q, daemon=True).start()
        else:
            self.drive_btn.set_label("Sign in")
            self.drive_row.set_subtitle("Sign in with Google — backups go to a private app folder on your own Drive")

    def do_backup(self):
        if not (self.cfg["drive"] or self.cfg["local"]):
            self.say("Turn on Google Drive or a local folder first")
            return
        if self.cfg["drive"] and not gdrive.signed_in():
            self.say("Sign in to Google first (or turn Google Drive off)")
            return
        def with_pass(pw, remember):
            self.cfg["remember_pass"] = remember
            core.save_config(self.cfg)
            if remember:
                core.remember_passphrase(pw)
            else:
                core.forget_passphrase()
            self.run_bg(lambda: self._backup(pw))
        self.ask_passphrase("Lock your backup", confirm=not core.saved_passphrase(), cb=with_pass)

    def _backup(self, pw):
        name = core.backup_name()
        local_dir = Path(self.cfg["local_dir"])
        work = local_dir / name if self.cfg["local"] else Path(tempfile.gettempdir()) / name
        self.set_progress("Packing & encrypting…")
        path, size, _ = core.create_backup(self.cfg, pw, work, progress=lambda m: self.set_progress(m))
        if self.cfg["local"]:
            core.prune_local(local_dir, self.cfg["keep"])
        if self.cfg["drive"]:
            self.set_progress(f"Uploading {core.human(size)} to Google Drive…", 0)
            gdrive.upload(path, name, progress=lambda d, t: self.set_progress(
                f"Uploading {core.human(d)} of {core.human(t)}", d / max(t, 1)))
            gdrive.prune(self.cfg["keep"])
            if not self.cfg["local"]:
                path.unlink()
        core.save_state(last_backup=name, last_size=size)
        self.say(f"Backed up {core.human(size)} ✓")
        ui(self._fill_lists)

    # ---------------------------------------------------------------- restore page
    def _page_restore(self):
        intro = Adw.PreferencesGroup(
            title="Restore or clone",
            description=("Pick a backup. From this computer, it puts everything back. From another computer "
                         "(your PC's backup on a new laptop, say), it clones that setup here and reinstalls its apps. "
                         "Your current setup is saved first, so nothing is lost."))
        self.list_group = Adw.PreferencesGroup(title="Your backups")
        rb = Gtk.Button(icon_name="view-refresh-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Refresh")
        rb.connect("clicked", lambda *_: self._fill_lists())
        self.list_group.set_header_suffix(rb)
        self.list_box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        self.list_box.add_css_class("boxed-list")
        self.list_group.add(self.list_box)

        other = Adw.PreferencesGroup(title="Have a backup file?")
        fr = Adw.ActionRow(title="Restore from a .lifeboat file", subtitle="A file you copied from a USB stick or another computer")
        fr.add_prefix(self.tile("restore", "document-open-symbolic"))
        fb = Gtk.Button(label="Choose file…", valign=Gtk.Align.CENTER)
        fb.connect("clicked", self._pick_file)
        fr.add_suffix(fb)
        other.add(fr)
        self._fill_lists()
        return self.page(intro, self.list_group, other)

    def _fill_lists(self):
        while (c := self.list_box.get_first_child()):
            self.list_box.remove(c)
        rows = core.local_backups(self.cfg["local_dir"]) if self.cfg["local"] or Path(self.cfg["local_dir"]).exists() else []
        def add_rows(rows):
            if not rows:
                self.list_box.append(Adw.ActionRow(title="No backups yet", subtitle="Make one on the Back up tab"))
            for b in rows:
                host = b["name"].rsplit("-", 4)[0] if b["name"].endswith(core.SUFFIX) else ""
                here = host == socket.gethostname()
                r = Adw.ActionRow(title=b["name"].replace(core.SUFFIX, ""),
                                  subtitle=f"{'Google Drive' if b['where'] == 'drive' else 'Local'} · {b['time']} · {core.human(b['size'])}"
                                           + ("" if here else "  ·  from another computer"))
                r.add_prefix(self.tile("drive" if b["where"] == "drive" else "local",
                                       "weather-overcast-symbolic" if b["where"] == "drive" else "drive-harddisk-usb-symbolic"))
                btn = Gtk.Button(label="Restore" if here else "Clone here", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action" if here else "destructive-action")
                btn.connect("clicked", lambda *_, bb=b: self.do_restore(bb))
                r.add_suffix(btn)
                dl = Gtk.Button(icon_name="user-trash-symbolic", valign=Gtk.Align.CENTER, tooltip_text="Delete this backup")
                dl.connect("clicked", lambda *_, bb=b: self.confirm("Delete this backup?", bb["name"], "Delete",
                                                                     lambda: self._delete(bb)))
                r.add_suffix(dl)
                self.list_box.append(r)
        add_rows(rows)
        if gdrive.signed_in():
            def go():
                try:
                    dr = gdrive.list_backups()
                except Exception as e:
                    self.say(f"Google Drive: {e}")
                    return
                def put():
                    while (c := self.list_box.get_first_child()):
                        self.list_box.remove(c)
                    add_rows(sorted(rows + dr, key=lambda b: b["time"], reverse=True))
                ui(put)
            threading.Thread(target=go, daemon=True).start()

    def _delete(self, b):
        def go():
            if b["where"] == "drive":
                gdrive.delete(b["id"])
            else:
                os.unlink(b["path"])
            ui(self._fill_lists)
        self.run_bg(go)

    def _pick_file(self, *_):
        d = Gtk.FileDialog(title="Choose a Lifeboat backup")
        f = Gtk.FileFilter(name="Lifeboat backups")
        f.add_pattern("*" + core.SUFFIX)
        fl = Gio.ListStore.new(Gtk.FileFilter)
        fl.append(f)
        d.set_filters(fl)
        def done(dlg, res):
            try:
                g = dlg.open_finish(res)
            except GLib.Error:
                return
            p = g.get_path()
            self.do_restore({"name": os.path.basename(p), "path": p, "where": "local", "size": os.path.getsize(p), "time": ""})
        d.open(self, None, done)

    def do_restore(self, b):
        def with_pass(pw, _remember):
            def go():
                src = b.get("path")
                if b["where"] == "drive":
                    src = str(Path(tempfile.gettempdir()) / b["name"])
                    self.set_progress("Downloading from Google Drive…", 0)
                    gdrive.download(b["id"], src, progress=lambda d, t: self.set_progress(
                        f"Downloading {core.human(d)} of {core.human(t)}", d / max(t, 1)))
                self.set_progress("Checking passphrase…")
                man, _pk = core.read_manifest(src, pw)
                clone = man.get("host") != socket.gethostname()
                items = ", ".join(i["label"] for i in core.ITEMS if i["id"] in man.get("items", []))
                body = (f"Backup from {man['host']} made {man['created'][:16].replace('T', ' ')}.\n\nIncludes: {items}."
                        + ("\n\nThis came from a different computer, so it will be cloned here. The monitor layout "
                           "of this computer is kept." if clone else "")
                        + "\n\nYour current setup is saved to ~/Lifeboat first. Running apps may need a log out and in.")
                def ok():
                    self.run_bg(lambda: self._restore(src, pw, clone, b["where"] == "drive"))
                ui(lambda: self.confirm("Clone this setup here?" if clone else "Restore this backup?", body,
                                        "Clone" if clone else "Restore", ok, destructive=False))
            self.run_bg(go)
        self.ask_passphrase("Unlock backup", confirm=False, cb=with_pass)

    def _restore(self, src, pw, clone, cleanup):
        res = core.restore_backup(src, pw, progress=lambda m: self.set_progress(m), clone=clone)
        if cleanup:
            try:
                os.unlink(src)
            except OSError:
                pass
        theme = res["manifest"].get("theme")
        if theme:
            self.set_progress(f"Applying theme {theme}…")
            core.reapply_theme(theme)
        missing = core.missing_packages(res["packages_file"]) if res["packages_file"] else []
        def after():
            msg = "Everything is back. Log out and in (or reboot) to see it all."
            if res["safety_copy"]:
                msg += f"\n\nYour previous setup was saved to\n{res['safety_copy']}"
            if missing:
                d = Adw.AlertDialog(heading="Restored ✓", body=msg + f"\n\n{len(missing)} apps from the backup aren't installed here yet. "
                                    "Install them now? A terminal opens and asks for your password.")
                d.add_response("later", "Later")
                d.add_response("install", f"Install {len(missing)} apps")
                d.set_response_appearance("install", Adw.ResponseAppearance.SUGGESTED)
                d.connect("response", lambda dlg, r: core.reinstall_in_terminal(res["packages_file"]) if r == "install" else None)
                d.present(self)
            else:
                Adw.AlertDialog(heading="Restored ✓", body=msg).present(self)
        ui(after)

    # ---------------------------------------------------------------- settings page
    def _page_settings(self):
        acc = Adw.PreferencesGroup(title="Google account")
        self.acc_row = Adw.ActionRow(title="Not signed in")
        self.acc_row.add_prefix(self.tile("drive", "avatar-default-symbolic"))
        self.acc_switch = Gtk.Button(label="Switch account", valign=Gtk.Align.CENTER)
        self.acc_switch.connect("clicked", self._sign_in)
        self.acc_btn = Gtk.Button(label="Sign in", valign=Gtk.Align.CENTER)
        self.acc_btn.connect("clicked", self._drive_btn)
        self.acc_row.add_suffix(self.acc_switch)
        self.acc_row.add_suffix(self.acc_btn)
        acc.add(self.acc_row)

        sec = Adw.PreferencesGroup(title="Security")
        self.pass_row = Adw.ActionRow(title="Passphrase", subtitle=self._pass_text())
        self.pass_row.add_prefix(self.tile("ssh", "dialog-password-symbolic"))
        fb = Gtk.Button(label="Forget", valign=Gtk.Align.CENTER)
        fb.connect("clicked", lambda *_: self._forget_pass())
        self.pass_row.add_suffix(fb)
        sec.add(self.pass_row)
        r1 = Adw.ActionRow(title="How it's protected", subtitle=("Files are packed, compressed and encrypted on this computer with AES-256 "
                                                                "(OpenSSL, PBKDF2 600k rounds) before anything is uploaded. Google only ever sees a locked file."),
                           subtitle_lines=4)
        r1.add_prefix(self.tile("shield", "security-high-symbolic"))
        sec.add(r1)
        r2 = Adw.ActionRow(title="What Google can see", subtitle=("Lifeboat asks only for its own private app folder on your Drive (drive.appdata). "
                                                                 "It can't read your other Drive files, and the folder is invisible in Drive's file list."),
                           subtitle_lines=4)
        r2.add_prefix(self.tile("info", "dialog-information-symbolic"))
        sec.add(r2)
        lg = Adw.PreferencesGroup(title="Legal")
        lr = Adw.ActionRow(title="Disclaimer and licence", subtitle="No warranty · MIT licence · not affiliated with Google or Omarchy", activatable=True)
        lr.add_prefix(self.tile("local", "text-x-generic-symbolic"))
        lr.add_suffix(Gtk.Image.new_from_icon_name("go-next-symbolic"))
        lr.connect("activated", lambda *_: self._show_terms())
        lg.add(lr)
        return self.page(acc, sec, lg)

    def _forget_pass(self):
        core.forget_passphrase()
        self._set("remember_pass", False)
        self.pass_row.set_subtitle(self._pass_text())
        if self.cfg["schedule"] != "off":  # automatic backups can't run without it
            self.sched.set_selected(0)
            self.say("Automatic backups are off now")

    def _pass_text(self):
        return "Remembered on this computer (automatic backups can run)" if core.saved_passphrase() else "Asked every time"

    def _on_sched(self, row, _p):
        kind = KINDS[row.get_selected()]
        if kind == self.cfg["schedule"]:
            return
        if kind != "off" and not core.saved_passphrase():
            def ok(pw, _remember):
                core.remember_passphrase(pw)
                self._set("remember_pass", True)
                self.pass_row.set_subtitle(self._pass_text())
                self._apply_sched(kind)
            self.ask_passphrase("Turn on automatic backups", confirm=True, cb=ok, remember=True, ok_label="Turn on",
                                cancel=lambda: row.set_selected(KINDS.index(self.cfg["schedule"])))
            return
        self._apply_sched(kind)

    def _apply_sched(self, kind):
        self._set("schedule", kind)
        core.set_schedule(kind)
        self.sched.set_subtitle(self._sched_text())
        self._refresh_status()


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id=core.APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        for name, fn in (("open-folder", self.open_folder), ("log", self.show_log), ("about", self.about)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", fn)
            self.add_action(a)

    def do_activate(self):
        if getattr(self, "_custom_activate", False):
            return
        w = self.props.active_window
        if w:  # opened again while running: bring it back if it was minimized
            mine = hypr.window()
            if mine:
                hypr.bring_back(mine)
            w.present()
            return
        w = Window(self)
        w.present()
        w.place()

    def open_folder(self, *_):
        d = core.load_config()["local_dir"]
        Path(d).mkdir(parents=True, exist_ok=True)
        Gio.AppInfo.launch_default_for_uri(f"file://{d}", None)

    def show_log(self, *_):
        core.LOG_FILE.touch()
        Gio.AppInfo.launch_default_for_uri(f"file://{core.LOG_FILE}", None)

    def about(self, *_):
        d = Adw.AboutDialog(application_name="Lifeboat for Omarchy", version=core.VERSION, developer_name="Omarchy Store",
                            website="https://omarchystore.com/app/lifeboat/", license_type=Gtk.License.MIT_X11,
                            comments="Back up, restore and clone your whole Omarchy setup.",
                            application_icon="lifeboat", issue_url="https://codeberg.org/kernlux/lifeboat/issues")
        d.add_legal_section("Disclaimer", None, Gtk.License.CUSTOM, legal.DISCLAIMER)
        d.present(self.props.active_window)


def run():
    App().run([])


def shots(out_dir):
    """Render each page to PNG (for the store listing / docs) without needing a visible window."""
    import time
    app = App()
    app._custom_activate = True
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    def on_activate(a):
        w = Window(a)
        w.set_default_size(820, 720)
        w.present()

        def snap(name, page, nxt):
            w.stack.set_visible_child_name(page)

            def do():
                paintable = Gtk.WidgetPaintable.new(w)
                snap = Gtk.Snapshot()
                paintable.snapshot(snap, w.get_width(), w.get_height())
                node = snap.to_node()
                if node is not None:
                    tex = w.get_native().get_renderer().render_texture(node, None)
                    tex.save_to_png(str(out / f"{name}.png"))
                    # crop to the window's own bounds (the texture can be the whole surface)
                    try:
                        import subprocess
                        subprocess.run(["magick", str(out / f"{name}.png"), "-trim", "+repage", str(out / f"{name}.png")], check=False)
                    except Exception:
                        pass
                    print("wrote", out / f"{name}.png")
                nxt()
                return False
            GLib.timeout_add(700, do)

        def done():
            a.quit()

        def terms_shot():
            w._show_terms()

            def do():
                paintable = Gtk.WidgetPaintable.new(w)
                snap = Gtk.Snapshot()
                paintable.snapshot(snap, w.get_width(), w.get_height())
                node = snap.to_node()
                if node is not None:
                    tex = w.get_native().get_renderer().render_texture(node, None)
                    tex.save_to_png(str(out / "terms.png"))
                    print("wrote", out / "terms.png")
                done()
                return False
            GLib.timeout_add(900, do)
        snap("backup", "backup", lambda: snap("restore", "restore", lambda: snap("settings", "settings", terms_shot)))
    app.connect("activate", on_activate)
    app.run([])
