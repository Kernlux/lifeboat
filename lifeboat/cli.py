"""Lifeboat command line: `lifeboat backup|restore|list|status|signin|signout|schedule`."""
import argparse
import getpass
import os
import sys
import tempfile
from pathlib import Path

from . import core, gdrive


def _pass(args, confirm=False):
    p = os.environ.get("LIFEBOAT_PASSPHRASE") or getattr(args, "passphrase", None) or core.saved_passphrase()
    if p:
        return p
    p = getpass.getpass("Passphrase: ")
    if confirm and getpass.getpass("Again: ") != p:
        sys.exit("Passphrases don't match")
    return p


def cmd_backup(args):
    cfg = core.load_config()
    if args.auto and not core.saved_passphrase() and not os.environ.get("LIFEBOAT_PASSPHRASE"):
        sys.exit("Automatic backups need a remembered passphrase (turn on 'Remember passphrase' in Lifeboat)")
    pw = _pass(args, confirm=not args.auto)
    name = core.backup_name()
    to_drive = args.drive if args.drive is not None else cfg["drive"]
    to_local = args.local if args.local is not None else cfg["local"]
    if args.out:
        to_local, to_drive = True, False
    if not (to_drive or to_local):
        sys.exit("No destination (use --drive and/or --local)")
    local_dir = Path(args.out or cfg["local_dir"])
    work = local_dir / name if to_local else Path(tempfile.gettempdir()) / name
    path, size, _ = core.create_backup(cfg, pw, work, progress=lambda m: print(m))
    print(f"Backup: {path} ({core.human(size)})")
    if to_local:
        core.prune_local(local_dir, cfg["keep"])
    if to_drive:
        print("Uploading to Google Drive…")
        fid = gdrive.upload(path, name, progress=lambda d, t: print(f"  {d * 100 // max(t, 1)}%", end="\r"))
        print(f"\nUploaded ({fid})")
        gdrive.prune(cfg["keep"])
        if not to_local:
            path.unlink()
    core.save_state(last_backup=name, last_size=size)


def cmd_list(args):
    cfg = core.load_config()
    rows = core.local_backups(cfg["local_dir"])
    if gdrive.signed_in():
        try:
            rows += gdrive.list_backups()
        except Exception as e:
            print("Drive:", e)
    for b in rows:
        print(f"{b['where']:6} {b['time']:17} {core.human(b['size']):>9}  {b['name']}")
    if not rows:
        print("No backups yet")


def cmd_restore(args):
    src = args.file
    cfg = core.load_config()
    if not os.path.exists(src):
        # treat as a Drive file name
        match = [b for b in gdrive.list_backups() if b["name"] == src or b["id"] == src]
        if not match:
            sys.exit(f"No such backup: {src}")
        dest = Path(tempfile.gettempdir()) / match[0]["name"]
        print("Downloading…")
        gdrive.download(match[0]["id"], dest)
        src = dest
    pw = _pass(args)
    man, pk = core.read_manifest(src, pw)
    import socket
    clone = args.clone or (man.get("host") != socket.gethostname() and not args.same)
    print(f"Backup from {man['host']} ({man['user']}) made {man['created']}: {', '.join(man['items'])}")
    if clone:
        print("This backup came from another computer: cloning its setup here (monitor layout stays as is).")
    if not args.yes and input("Restore it over this computer's setup? [y/N] ").lower() != "y":
        return
    res = core.restore_backup(src, pw, progress=lambda m: print(m), clone=clone)
    if res["safety_copy"]:
        print("Your previous setup was saved to", res["safety_copy"])
    theme = res["manifest"].get("theme")
    if theme:
        print("Re-applying theme", theme)
        core.reapply_theme(theme)
    if res["packages_file"]:
        n = core.missing_packages(res["packages_file"])
        if n:
            if args.yes or input(f"Reinstall {len(n)} missing apps now? [Y/n] ").lower() != "n":
                core.reinstall_in_terminal(res["packages_file"])
            else:
                print("Later, run:\n  ", core.reinstall_command(res["packages_file"]))
    print("Done. Log out and back in (or reboot) to see everything.")


def cmd_status(args):
    st = core.load_state()
    cfg = core.load_config()
    print("Last backup:", st.get("last_backup", "never"))
    print("Schedule:   ", cfg["schedule"], f"(next: {core.next_run()})" if cfg["schedule"] != "off" else "")
    print("Google:     ", gdrive.account_email() or "not signed in")
    print("Local dir:  ", cfg["local_dir"] if cfg["local"] else "off")


def cmd_signin(args):
    print("Opening your browser to sign in to Google…")
    print("Signed in as", gdrive.sign_in())


def cmd_signout(args):
    gdrive.sign_out()
    print("Signed out")


def cmd_schedule(args):
    cfg = core.load_config()
    cfg["schedule"] = args.kind
    core.save_config(cfg)
    core.set_schedule(args.kind)
    print("Schedule:", args.kind, core.next_run() or "")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lifeboat", description="Lifeboat for Omarchy — backup & restore")
    ap.add_argument("--version", action="version", version=f"Lifeboat {core.VERSION}")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("backup", help="make a backup now")
    b.add_argument("--auto", action="store_true", help="unattended (for the timer)")
    b.add_argument("--drive", action="store_true", default=None)
    b.add_argument("--local", action="store_true", default=None)
    b.add_argument("--out", help="write to this folder instead of the configured one")
    b.add_argument("--passphrase")
    b.set_defaults(fn=cmd_backup)
    r = sub.add_parser("restore", help="restore a backup file (or a Drive backup by name)")
    r.add_argument("file")
    r.add_argument("--yes", "-y", action="store_true")
    r.add_argument("--clone", action="store_true", help="treat as another computer's backup (skip monitor layout etc.)")
    r.add_argument("--same", action="store_true", help="force same-computer restore")
    r.add_argument("--passphrase")
    r.set_defaults(fn=cmd_restore)
    sub.add_parser("list", help="list backups").set_defaults(fn=cmd_list)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("signin", help="connect Google Drive").set_defaults(fn=cmd_signin)
    sub.add_parser("signout").set_defaults(fn=cmd_signout)
    s = sub.add_parser("schedule", help="off | daily | weekly")
    s.add_argument("kind", choices=["off", "daily", "weekly"])
    s.set_defaults(fn=cmd_schedule)
    sh = sub.add_parser("shots", help="render app screenshots to a folder (dev)")
    sh.add_argument("out")
    sh.set_defaults(fn=lambda a: __import__("lifeboat.ui", fromlist=["shots"]).shots(a.out))
    args = ap.parse_args(argv)
    if not args.cmd:
        from . import ui
        return ui.run()
    try:
        args.fn(args)
    except (ValueError, RuntimeError, gdrive.NotSignedIn, TimeoutError) as e:
        sys.exit(f"lifeboat: {e}")
