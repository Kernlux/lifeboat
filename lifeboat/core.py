"""Lifeboat for Omarchy — core: what to save, archive/encrypt, restore, settings.

Zero third-party dependencies. The archive pipeline is
    tar (streaming) | zstd | openssl enc -aes-256-cbc -pbkdf2
so even a multi-gigabyte backup never sits in RAM. Nothing leaves the
computer unencrypted; the passphrase never leaves the computer at all.
"""
import json
import os
import secrets
import shutil
import socket
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

APP_ID = "com.omarchystore.Lifeboat"
APP_NAME = "Lifeboat"
VERSION = "1.1.0"
HOME = Path.home()
CONF_DIR = HOME / ".config" / "lifeboat"
CONF_FILE = CONF_DIR / "config.json"
PASS_FILE = CONF_DIR / "passphrase"
STATE_FILE = CONF_DIR / "state.json"
LOG_FILE = CONF_DIR / "lifeboat.log"
DEFAULT_LOCAL = HOME / "Lifeboat"
SUFFIX = ".lifeboat"  # <host>-<date>.lifeboat  = tar.zst, AES-256 encrypted

PBKDF2_ITER = "600000"

# ---------------------------------------------------------------- what to save
# Each item: id, label, blurb, paths (relative to $HOME), excludes (tar
# --exclude patterns, relative to the archive root), default on/off.
ITEMS = [
    {
        "id": "hermes",
        "label": "Hermes agent",
        "blurb": "Config, API keys, memory, skills, sessions, cron jobs, plugins, the desktop app's settings",
        "paths": [".hermes", ".config/Hermes"],
        "exclude": [
            ".hermes/hermes-agent", ".hermes/cache", ".hermes/lsp", ".hermes/bin",
            ".hermes/logs", ".hermes/image_cache", ".hermes/audio_cache",
            ".hermes/bootstrap-cache", ".hermes/attachments", ".hermes/*.lock",
            ".hermes/*.sock", ".hermes/*.pid", ".hermes/**/__pycache__",
            ".config/Hermes/Cache", ".config/Hermes/GPUCache", ".config/Hermes/DawnCache",
            ".config/Hermes/Code Cache", ".config/Hermes/Service Worker",
            ".config/Hermes/*.log", ".config/Hermes/SingletonLock", ".config/Hermes/SingletonSocket",
            ".config/Hermes/SingletonCookie",
        ],
        "default": True,
    },
    {
        "id": "desktop",
        "label": "Omarchy desktop",
        "blurb": "Hyprland, Waybar, Walker, terminal, theme, keybindings, every app's settings in ~/.config",
        "paths": [".config", ".local/share/applications", ".local/share/omarchy",
                  ".local/share/fonts", ".local/share/icons", ".local/share/themes",
                  ".icons", ".themes", ".fonts"],
        "exclude": [
            ".config/lifeboat",
            ".config/chromium", ".config/google-chrome*", ".config/BraveSoftware",
            ".config/microsoft-edge*", ".config/vivaldi*", ".config/discord", ".config/Slack",
            ".config/Code", ".config/Cursor", ".config/spotify", ".config/Signal",
            ".config/Electron", ".config/obsidian", ".config/1Password", ".config/Zed",
            ".config/*/Cache", ".config/*/GPUCache", ".config/*/DawnCache", ".config/*/Code Cache",
            ".config/*/CachedData", ".config/*/Service Worker", ".config/**/*.sock",
            ".config/browser-harness", ".config/pulse/*-runtime", ".config/*/logs",
        ],
        "default": True,
    },
    {
        "id": "shell",
        "label": "Shell and dotfiles",
        "blurb": "~/.bashrc, ~/.zshrc, ~/.profile, git config, ~/.local/bin scripts",
        "paths": [".bashrc", ".bash_profile", ".bash_logout", ".zshrc", ".zprofile", ".profile",
                  ".gitconfig", ".gitignore_global", ".inputrc", ".tmux.conf", ".vimrc",
                  ".local/bin", ".XCompose", ".Xresources"],
        "exclude": [],
        "default": True,
    },
    {
        "id": "ssh",
        "label": "SSH keys and known hosts",
        "blurb": "~/.ssh — encrypted like everything else, only you can open it",
        "paths": [".ssh"],
        "exclude": [],
        "default": True,
    },
    {
        "id": "packages",
        "label": "Installed apps list",
        "blurb": "Names of every app you installed, so a restore can reinstall them in one command",
        "paths": [],
        "exclude": [],
        "default": True,
    },
]

MANIFEST = "lifeboat-manifest.json"
PKG_FILE = "lifeboat-packages.txt"


# ------------------------------------------------------------------ settings
def load_config():
    cfg = {
        "items": {i["id"]: i["default"] for i in ITEMS},
        "extra": [],               # extra folders (absolute paths)
        "drive": True,
        "local": False,
        "local_dir": str(DEFAULT_LOCAL),
        "keep": 5,                 # keep the last N backups per destination
        "schedule": "off",         # off | daily | weekly
        "remember_pass": False,
    }
    try:
        cfg.update(json.loads(CONF_FILE.read_text()))
    except Exception:
        pass
    return cfg


def save_config(cfg):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    CONF_FILE.write_text(json.dumps(cfg, indent=2))


def load_state():
    try:
        return json.loads(STATE_FILE.read_text())
    except Exception:
        return {}


def save_state(**kw):
    st = load_state()
    st.update(kw)
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(st, indent=2))


def new_passphrase():
    """Easy to copy by hand (no 0/o, 1/l/i), about 79 bits of randomness."""
    abc = "abcdefghjkmnpqrstuvwxyz23456789"
    return "-".join("".join(secrets.choice(abc) for _ in range(4)) for _ in range(4))


def remember_passphrase(p):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(PASS_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(p)


def forget_passphrase():
    try:
        PASS_FILE.unlink()
    except FileNotFoundError:
        pass


def saved_passphrase():
    try:
        return PASS_FILE.read_text()
    except FileNotFoundError:
        return None


def log(msg):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


# ------------------------------------------------------------------ helpers
def drives():
    """Mounted drives a backup can be saved on: [{name, kind, path, free, size, fs}], this computer first."""
    try:
        out = subprocess.run(["lsblk", "-J", "-b", "-o", "LABEL,MODEL,FSTYPE,SIZE,MOUNTPOINTS,TRAN,HOTPLUG"],
                             capture_output=True, text=True, timeout=10).stdout
        tree = json.loads(out)["blockdevices"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        tree = []
    home = Path.home()
    found = [{"name": "This computer", "kind": "Main drive", "path": str(home), "fs": ""}]

    def walk(dev, model, usb):
        model = (dev.get("model") or model or "").strip()
        usb = usb or dev.get("tran") == "usb" or bool(dev.get("hotplug"))
        mounts = [m for m in dev.get("mountpoints") or [] if m and m.startswith("/")]
        system = any(m == "/" or m == "/home" or m.startswith(("/boot", "/efi")) for m in mounts)
        if mounts and not system:
            path = min(mounts, key=len)
            found.append({"name": dev.get("label") or model or Path(path).name,
                          "kind": "USB drive" if usb else "Internal drive", "path": path, "fs": dev.get("fstype") or ""})
        for child in dev.get("children") or []:
            walk(child, model, usb)

    for dev in tree:
        walk(dev, "", False)
    usable = []
    for d in found:
        try:
            u = shutil.disk_usage(d["path"])
        except OSError:
            continue
        if os.access(d["path"], os.W_OK):
            usable.append({**d, "free": u.free, "size": u.total})
    return usable


def human(n):
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} {u}" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def du(paths, excludes=()):
    """Approximate size of paths (bytes), honouring the same excludes tar gets."""
    import fnmatch
    total = 0
    for rel in paths:
        p = HOME / rel
        if not p.exists():
            continue
        if p.is_file():
            total += p.stat().st_size
            continue
        for root, dirs, files in os.walk(p):
            r = os.path.relpath(root, HOME)
            dirs[:] = [d for d in dirs if not any(
                fnmatch.fnmatch(os.path.join(r, d), pat) or fnmatch.fnmatch(d, pat.split("/")[-1]) and "**" in pat
                for pat in excludes)]
            if any(fnmatch.fnmatch(r, pat) for pat in excludes):
                dirs[:] = []
                continue
            for f in files:
                try:
                    total += os.lstat(os.path.join(root, f)).st_size
                except OSError:
                    pass
    return total


def item_size(item):
    return du(item["paths"], item["exclude"])


def package_list():
    out = []
    try:
        exp = subprocess.run(["pacman", "-Qqe"], capture_output=True, text=True).stdout.split()
        foreign = set(subprocess.run(["pacman", "-Qqm"], capture_output=True, text=True).stdout.split())
        out.append("# Lifeboat — explicitly installed packages (pacman -Qqe)")
        out.append("# Lines marked [aur] came from the AUR / a third-party repo.")
        for p in exp:
            out.append(f"{p} [aur]" if p in foreign else p)
    except Exception as e:
        out.append(f"# could not list packages: {e}")
    return "\n".join(out) + "\n"


def backup_name():
    return f"{socket.gethostname()}-{datetime.now():%Y-%m-%d-%H%M%S}{SUFFIX}"


def _check_tools():
    for t in ("tar", "zstd", "openssl"):
        if not shutil.which(t):
            raise RuntimeError(f"{t} is not installed (sudo pacman -S {t})")


# ------------------------------------------------------------------ backup
def _bytes_read(pid):
    """How much a running process has read so far, from the kernel's own counter."""
    try:
        return int(Path(f"/proc/{pid}/io").read_text().split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def create_backup(cfg, passphrase, out_path, progress=None, stats=None):
    """Write an encrypted archive to out_path. progress(msg) is called with text;
    stats(done, total, written) twice a second: files packed, all files, size of the backup so far."""
    _check_tools()
    say = progress or (lambda m: None)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="lifeboat-"))
    try:
        # manifest + package list live inside the archive
        chosen = [i for i in ITEMS if cfg["items"].get(i["id"], i["default"])]
        manifest = {
            "app": APP_NAME, "version": VERSION, "host": socket.gethostname(),
            "user": os.environ.get("USER", ""), "home": str(HOME),
            "created": datetime.now().isoformat(timespec="seconds"),
            "items": [i["id"] for i in chosen], "extra": cfg.get("extra", []),
            "theme": saved_theme(),
        }
        (tmp / MANIFEST).write_text(json.dumps(manifest, indent=2))
        if cfg["items"].get("packages", True):
            (tmp / PKG_FILE).write_text(package_list())

        # build tar argument list: home-relative paths + extras as absolute
        files = []
        excludes = []
        for i in chosen:
            files += [p for p in i["paths"] if (HOME / p).exists()]
            excludes += i["exclude"]
        extras = [e for e in cfg.get("extra", []) if os.path.exists(e)]
        files = sorted(set(files))
        # Drop paths already covered by a parent path (e.g. .config/Hermes when
        # .config itself is selected) so tar does not archive them twice.
        files = [f for f in files if not any(
            f != other and f.startswith(other.rstrip("/") + "/") for other in files)]
        if not files and not extras:
            raise RuntimeError("Nothing selected to back up")

        say("Measuring your files…")
        total = max(1, sum(item_size(i) for i in chosen) + du(extras, []))
        say("Backing up")
        tar_cmd = ["tar", "--create", "--warning=no-file-changed", "--ignore-failed-read",
                   "-C", str(tmp), MANIFEST]
        if (tmp / PKG_FILE).exists():
            tar_cmd.append(PKG_FILE)
        for ex in excludes:
            tar_cmd.append(f"--exclude=./{ex}")
        tar_cmd += ["-C", str(HOME)] + [f"./{f}" for f in files]
        for e in extras:
            # extras are stored under lifeboat-extra/<absolute path without leading />
            tar_cmd += ["--transform", f"s|^{e.lstrip('/')}|lifeboat-extra/{e.lstrip('/')}|",
                        "-C", "/", e.lstrip("/")]

        tar = subprocess.Popen(tar_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        zst = subprocess.Popen(["zstd", "-T0", "-3", "-q"], stdin=tar.stdout,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        tar.stdout.close()
        part = str(out_path) + ".part"
        # pass the passphrase over a pipe (never on the command line / env)
        r, w = os.pipe()
        os.write(w, passphrase.encode())
        os.close(w)
        enc = subprocess.Popen(["openssl", "enc", "-aes-256-cbc", "-salt", "-pbkdf2", "-iter", PBKDF2_ITER,
                                "-md", "sha256", "-pass", f"fd:{r}", "-out", part],
                               stdin=zst.stdout, stderr=subprocess.PIPE, pass_fds=(r,))
        os.close(r)
        zst.stdout.close()
        while True:
            try:
                _, enc_err = enc.communicate(timeout=0.5)
                break
            except subprocess.TimeoutExpired:
                if stats and os.path.exists(part):
                    stats(min(_bytes_read(zst.pid), total), total, os.path.getsize(part))
        zst.wait()
        tar_err = tar.stderr.read().decode(errors="replace")
        tar.wait()
        if enc.returncode != 0:
            raise RuntimeError("Encryption failed: " + enc_err.decode(errors="replace").strip())
        if zst.returncode != 0:
            raise RuntimeError("Compression failed")
        if tar.returncode not in (0, 1):  # 1 = "some files changed while reading", fine
            raise RuntimeError("Packing failed: " + tar_err.strip()[-400:])
        os.replace(part, out_path)
        size = out_path.stat().st_size
        log(f"backup {out_path} ({human(size)})")
        return out_path, size, manifest
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _decrypt_to(enc_path, passphrase, dest_tar_zst):
    r, w = os.pipe()
    os.write(w, passphrase.encode())
    os.close(w)
    p = subprocess.run(["openssl", "enc", "-d", "-aes-256-cbc", "-pbkdf2", "-iter", PBKDF2_ITER,
                        "-md", "sha256", "-pass", f"fd:{r}", "-in", str(enc_path), "-out", str(dest_tar_zst)],
                       capture_output=True, pass_fds=(r,))
    os.close(r)
    if p.returncode != 0:
        try:
            os.unlink(dest_tar_zst)
        except FileNotFoundError:
            pass
        raise ValueError("Wrong passphrase (or the file is damaged)")


def read_manifest(enc_path, passphrase):
    """Decrypt just enough to read the manifest + package list. Returns (manifest, packages_text)."""
    _check_tools()
    tmp = Path(tempfile.mkdtemp(prefix="lifeboat-"))
    try:
        tz = tmp / "a.tar.zst"
        _decrypt_to(enc_path, passphrase, tz)
        out = subprocess.run(["tar", "--extract", "--zstd", "-O", "-f", str(tz), MANIFEST],
                             capture_output=True, text=True)
        if out.returncode != 0:
            raise ValueError("Not a Lifeboat backup")
        man = json.loads(out.stdout)
        pk = subprocess.run(["tar", "--extract", "--zstd", "-O", "-f", str(tz), PKG_FILE],
                            capture_output=True, text=True).stdout
        return man, pk
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ restore
CLONE_SKIP = [
    ".config/hypr/monitors.conf",       # other screen, other layout
    ".config/monitors.xml",
    ".hermes/gateway.pid", ".hermes/gateway.sock", ".hermes/gateway.lock", ".hermes/auth.lock",
    ".hermes/gateway_state.json", ".hermes/processes.json", ".hermes/install_id",
    ".hermes/kanban.db-shm", ".hermes/kanban.db-wal", ".hermes/kanban.db.*.lock",
    ".config/Hermes/SingletonLock", ".config/Hermes/SingletonSocket", ".config/Hermes/SingletonCookie",
]


def restore_backup(enc_path, passphrase, progress=None, safety=True, restore_extra=True, clone=False):
    """Put a backup back. Makes a safety copy of what's about to be replaced first.
    clone=True means "this is a different computer": machine-specific files are skipped.
    Returns dict(manifest, safety_copy, packages_file, skipped)."""
    _check_tools()
    say = progress or (lambda m: None)
    tmp = Path(tempfile.mkdtemp(prefix="lifeboat-"))
    try:
        say("Unlocking backup…")
        tz = tmp / "a.tar.zst"
        _decrypt_to(enc_path, passphrase, tz)
        say("Unpacking…")
        stage = tmp / "stage"
        stage.mkdir()
        p = subprocess.run(["tar", "--extract", "--zstd", "-f", str(tz), "-C", str(stage)],
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError("Unpack failed: " + p.stderr.strip()[-400:])
        try:
            manifest = json.loads((stage / MANIFEST).read_text())
        except Exception:
            raise ValueError("Not a Lifeboat backup (no manifest)")

        tops = [d for d in os.listdir(stage) if d not in (MANIFEST, PKG_FILE, "lifeboat-extra")]
        skipped = []
        if clone:
            import glob as _g
            for pat in CLONE_SKIP:
                for hit in _g.glob(str(stage / pat)):
                    try:
                        os.unlink(hit)
                        skipped.append(os.path.relpath(hit, stage))
                    except OSError:
                        pass

        safety_copy = None
        if safety and tops:
            say("Saving a copy of your current setup first…")
            DEFAULT_LOCAL.mkdir(parents=True, exist_ok=True)
            safety_copy = DEFAULT_LOCAL / f"before-restore-{datetime.now():%Y-%m-%d-%H%M}.tar.zst"
            existing = [t for t in tops if (HOME / t).exists()]
            if existing:
                cmd = ["tar", "--create", "--zstd", "--warning=no-file-changed", "--ignore-failed-read",
                       "-f", str(safety_copy), "-C", str(HOME)] + existing
                subprocess.run(cmd, capture_output=True)
            else:
                safety_copy = None

        say("Putting files back…")
        # copy over the top of $HOME (keeps files that aren't in the backup)
        for t in tops:
            src = stage / t
            dst = HOME / t
            if src.is_dir() and not src.is_symlink():
                shutil.copytree(src, dst, symlinks=True, dirs_exist_ok=True)
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if dst.is_dir() and not dst.is_symlink():
                    shutil.rmtree(dst)
                shutil.copy2(src, dst, follow_symlinks=False)
        if restore_extra and (stage / "lifeboat-extra").exists():
            shutil.copytree(stage / "lifeboat-extra", Path("/"), symlinks=True, dirs_exist_ok=True)

        pk_out = None
        if (stage / PKG_FILE).exists():
            DEFAULT_LOCAL.mkdir(parents=True, exist_ok=True)
            pk_out = DEFAULT_LOCAL / "packages-to-reinstall.txt"
            shutil.copy2(stage / PKG_FILE, pk_out)
        log(f"restore {enc_path} clone={clone} (safety copy: {safety_copy})")
        return {"manifest": manifest, "safety_copy": safety_copy, "packages_file": pk_out, "skipped": skipped}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def reinstall_command(pk_file):
    """One command that reinstalls the saved package list (needs yay for AUR ones)."""
    return (f"grep -v '^#' '{pk_file}' | sed 's/ \\[aur\\]//' | "
            "xargs yay -S --needed --noconfirm")


def missing_packages(pk_file):
    """Packages from the saved list that aren't installed on this computer."""
    want = []
    for line in Path(pk_file).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            want.append(line.split()[0])
    have = set(subprocess.run(["pacman", "-Qq"], capture_output=True, text=True).stdout.split())
    return [p for p in want if p not in have]


def reinstall_in_terminal(pk_file):
    """Open the user's terminal and reinstall the missing apps (asks for sudo there)."""
    missing = missing_packages(pk_file)
    if not missing:
        return 0
    script = CONF_DIR / "reinstall.sh"
    script.write_text("#!/bin/bash\n"
                      "echo '🛟 Lifeboat — reinstalling your apps (' " + str(len(missing)) + " ' to go)'\n"
                      "echo\n"
                      "yay -S --needed " + " ".join(missing) + " || sudo pacman -S --needed " + " ".join(missing) + "\n"
                      "echo\n"
                      "echo 'Done. You can close this window.'\n"
                      "read -r -p 'Press Enter to close'\n")
    script.chmod(0o755)
    term = shutil.which("omarchy-launch-terminal") or shutil.which("alacritty") or shutil.which("kitty") or shutil.which("ghostty")
    if not term:
        raise RuntimeError("No terminal found to run the reinstall in")
    if term.endswith("omarchy-launch-terminal"):
        subprocess.Popen([term, str(script)])
    elif term.endswith("ghostty"):
        subprocess.Popen([term, "-e", str(script)])
    else:
        subprocess.Popen([term, "-e", "bash", str(script)])
    return len(missing)


def saved_theme():
    """Theme name as Omarchy reports it (recorded in the manifest at backup time)."""
    for cmd in (["omarchy-theme-current"],):
        try:
            n = subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout.strip()
            if n and n.lower() not in ("unknown", "none", ""):
                return n
        except Exception:
            pass
    link = HOME / ".config" / "omarchy" / "current" / "theme"
    try:
        return Path(os.readlink(link)).name
    except OSError:
        return None


def reapply_theme(name):
    if name and shutil.which("omarchy-theme-set"):
        subprocess.run(["omarchy-theme-set", name], capture_output=True, timeout=120)
        return name
    return None


# ------------------------------------------------------------------ local store
def local_backups(folder):
    out = []
    try:
        for p in Path(folder).iterdir():
            if p.name.endswith(SUFFIX):
                st = p.stat()
                out.append({"name": p.name, "path": str(p), "size": st.st_size,
                            "time": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"),
                            "where": "local"})
    except FileNotFoundError:
        pass
    return sorted(out, key=lambda b: b["time"], reverse=True)


def prune_local(folder, keep):
    for b in local_backups(folder)[keep:]:
        try:
            os.unlink(b["path"])
            log(f"pruned {b['path']}")
        except OSError:
            pass


# ------------------------------------------------------------------ schedule
TIMER_DIR = HOME / ".config" / "systemd" / "user"


def set_schedule(kind):
    """kind: off | daily | weekly. Uses a systemd user timer."""
    TIMER_DIR.mkdir(parents=True, exist_ok=True)
    svc = TIMER_DIR / "lifeboat.service"
    tim = TIMER_DIR / "lifeboat.timer"
    if kind == "off":
        subprocess.run(["systemctl", "--user", "disable", "--now", "lifeboat.timer"], capture_output=True)
        for f in (svc, tim):
            try:
                f.unlink()
            except FileNotFoundError:
                pass
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        return
    exe = shutil.which("lifeboat") or str(HOME / ".local/bin/lifeboat")
    svc.write_text(f"""[Unit]
Description=Lifeboat for Omarchy — automatic backup

[Service]
Type=oneshot
ExecStart={exe} backup --auto
""")
    cal = "daily" if kind == "daily" else "weekly"
    tim.write_text(f"""[Unit]
Description=Lifeboat for Omarchy — {cal} backup

[Timer]
OnCalendar={cal}
Persistent=true
RandomizedDelaySec=15m

[Install]
WantedBy=timers.target
""")
    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", "lifeboat.timer"], capture_output=True)


def next_run():
    p = subprocess.run(["systemctl", "--user", "show", "lifeboat.timer", "-p", "NextElapseUSecRealtime", "--value"],
                       capture_output=True, text=True)
    return p.stdout.strip() or None
