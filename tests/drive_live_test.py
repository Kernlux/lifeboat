"""Live Google Drive test for Lifeboat, in a sandbox HOME, driving the OAuth consent in the social browser (:9333)."""
import asyncio, os, subprocess, sys, tempfile, threading, time, json
os.environ["HOME"] = tempfile.mkdtemp(prefix="lb-drive.")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lifeboat import core, gdrive   # noqa
from playwright.async_api import async_playwright

captured = {}
def fake_open(url):
    captured["url"] = url
    return True

async def consent(url):
    async with async_playwright() as p:
        b = await p.chromium.connect_over_cdp("http://127.0.0.1:9333")
        pg = await b.contexts[0].new_page()
        await pg.goto(url); await pg.wait_for_timeout(5000)
        for step in range(8):
            t = await pg.inner_text("body")
            await pg.screenshot(path=f"/tmp/consent{step}.png")
            if pg.url.startswith("http://127.0.0.1"):
                print("callback reached:", pg.url[:120]); break
            # account chooser
            acct = pg.get_by_text(os.environ["LIFEBOAT_TEST_ACCOUNT"]).first
            if await acct.count() and "accounts.google.com" in pg.url and "oauth/id" in pg.url or "signinchooser" in pg.url:
                try:
                    await acct.click(); await pg.wait_for_timeout(4000); continue
                except Exception:
                    pass
            for name in ("Continue", "Allow", "Select all"):
                btn = pg.get_by_role("button", name=name)
                if await btn.count():
                    if name == "Select all":
                        cb = pg.get_by_role("checkbox").first
                        if await cb.count() and not await cb.is_checked():
                            await cb.click(); await pg.wait_for_timeout(500)
                        continue
                    await btn.first.click(); await pg.wait_for_timeout(4000); break
            else:
                cb = pg.get_by_role("checkbox")
                if await cb.count():
                    for i in range(await cb.count()):
                        if not await cb.nth(i).is_checked():
                            await cb.nth(i).click()
                    await pg.wait_for_timeout(500)
                    continue
                print("step", step, "url", pg.url[:80], "\n", t[:300].replace("\n", " | "))
                await pg.wait_for_timeout(3000)
        await pg.close()

def run_signin():
    try:
        captured["email"] = gdrive.sign_in(open_browser=fake_open, timeout=120)
    except Exception as e:
        captured["err"] = e

t = threading.Thread(target=run_signin); t.start()
while "url" not in captured: time.sleep(0.2)
asyncio.run(consent(captured["url"]))
t.join()
if "err" in captured:
    print("SIGN-IN FAILED:", captured["err"]); sys.exit(1)
print("signed in as", captured["email"])
print("quota", gdrive.quota())

# real backup of the sandbox home + upload + list + download + restore
os.makedirs(os.path.expanduser("~/.config/hypr"), exist_ok=True)
open(os.path.expanduser("~/.config/hypr/bindings.conf"), "w").write("bind=SUPER,T,exec,terminal\n")
open(os.path.expanduser("~/.bashrc"), "w").write("alias hi=echo\n")
cfg = core.load_config(); cfg["drive"] = True; cfg["local"] = False; cfg["keep"] = 2
name = core.backup_name()
path, size, man = core.create_backup(cfg, "test pass 123", os.path.join(tempfile.gettempdir(), name))
print("backup", name, size, "bytes")
fid = gdrive.upload(path, name, progress=lambda d, t: None)
print("uploaded", fid)
lst = gdrive.list_backups(); print("drive list:", [(b["name"], b["size"]) for b in lst][:5])
assert any(b["id"] == fid for b in lst)
dl = os.path.join(tempfile.gettempdir(), "dl-" + name)
gdrive.download(fid, dl); print("downloaded", os.path.getsize(dl), "bytes; identical:", open(dl, "rb").read() == open(path, "rb").read())
os.remove(os.path.expanduser("~/.bashrc"))
res = core.restore_backup(dl, "test pass 123", clone=False)
print("restored; bashrc back:", os.path.exists(os.path.expanduser("~/.bashrc")))
gdrive.prune(0); print("after prune:", len(gdrive.list_backups()))
print("DRIVE TEST PASSED")
