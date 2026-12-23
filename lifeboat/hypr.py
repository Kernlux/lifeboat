"""Window control on Hyprland, where GTK's own minimize request is ignored.

Only talks to the running compositor, and only about Lifeboat's own window.
Every call fails quietly, so on any other desktop GTK's behaviour is used.
"""
import json
import os
import shutil
import subprocess

MINIMIZED = "special:minimized"  # where Omarchy and its docks keep minimized windows
WIDTH, HEIGHT, MARGIN = 920, 980, 60


def active():
    return bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"))


def _run(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None


def _json(what):
    p = _run("hyprctl", what, "-j")
    try:
        return json.loads(p.stdout) if p else None
    except ValueError:
        return None


def _dispatch(lua):
    p = _run("hyprctl", "dispatch", lua)
    return bool(p and p.stdout.strip() == "ok")


def window():
    """Lifeboat's own window as Hyprland sees it, or None."""
    if not active():
        return None
    return next((c for c in _json("clients") or [] if c["pid"] == os.getpid() and c["mapped"]), None)


def _monitor():
    mons = _json("monitors") or []
    return next((m for m in mons if m["focused"]), mons[0] if mons else None)


def float_window(w):
    """Loose, normal-sized and centred, instead of filling the screen."""
    mons = _json("monitors") or []
    m = next((m for m in mons if m["id"] == w["monitor"]), None)
    if not m:
        return False
    mw, mh = m["width"] / m["scale"], m["height"] / m["scale"]
    if m["transform"] % 2:
        mw, mh = mh, mw
    left, top, right, bottom = m["reserved"]
    width = int(min(WIDTH, mw - left - right - MARGIN))
    height = int(min(HEIGHT, mh - top - bottom - MARGIN))
    x = int(m["x"] + left + (mw - left - right - width) / 2)
    y = int(m["y"] + top + (mh - top - bottom - height) / 2)
    sel = f'window = "address:{w["address"]}"'
    return (_dispatch(f'hl.dsp.window.float({{ action = "on", {sel} }})')
            and _dispatch(f'hl.dsp.window.resize({{ x = {width}, y = {height}, {sel} }})')
            and _dispatch(f'hl.dsp.window.move({{ x = {x}, y = {y}, {sel} }})'))


def bring_back(w):
    """Take the window off the hidden minimized workspace, onto the one in view."""
    if w["workspace"]["name"] != MINIMIZED:
        return
    m = _monitor()
    if m:
        _dispatch(f'hl.dsp.window.move({{ workspace = "{m["activeWorkspace"]["id"]}", follow = true, '
                  f'window = "address:{w["address"]}" }})')


def hide_titlebar(w):
    """Lifeboat draws its own buttons; Omarchy's title bar on top would repeat them."""
    for tag in w.get("tags", []):
        if tag.rstrip("*") == "omarchy-titlebar":
            _dispatch(f'hl.dsp.window.tag({{ tag = "-{tag}", window = "address:{w["address"]}" }})')


def toggle_maximized(w):
    return _dispatch(f'hl.dsp.window.fullscreen({{ mode = "maximized", action = "toggle", window = "address:{w["address"]}" }})')


def minimize(w):
    """Same as Omarchy's own minimize, so its dock can bring the window back."""
    if not shutil.which("omarchy-hyprland-window-minimize"):
        return False
    _run("omarchy-hyprland-window-minimize", w["address"])
    now = window()
    return bool(now and now["workspace"]["name"] == MINIMIZED)
