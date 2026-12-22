# Security notes: Lifeboat

Last reviewed: 2026-10-19 (hand review plus grep; not a guarantee that no vulnerability exists).

## What runs as root
Nothing at runtime. The only privileged step is reinstalling missing apps, which opens your terminal and asks for your password there (`yay -S` / `sudo pacman -S`). The PKGBUILD only copies files.

## Network hosts (verified by grep)
Only when you turn on Google Drive backup: `accounts.google.com` (sign-in), `oauth2.googleapis.com` (token, revoke), `www.googleapis.com` (Drive appData scope only). The sign-in redirect listener binds to `127.0.0.1` on a random port (`gdrive.py:122`), not to all interfaces. No telemetry.

## Changes in this review
Removed the `curl | bash` install line from the README; it now points to the store or a checksum-verified local package.

## Not checked
Restore/extract code (tar handling of hostile archives) was not audited in this pass.
