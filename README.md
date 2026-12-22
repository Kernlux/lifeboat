# 🛟 Lifeboat for Omarchy

**Your whole Omarchy, saved.** Back up Hermes, your themes, settings, dotfiles, SSH keys and the list of every app you installed to your own Google Drive, locked with a passphrase only you know. Restore it after a disaster, or clone your exact setup onto a second computer.

Free. Open source (MIT). No account with us, no server of ours: your backups live in a private app folder on **your** Google Drive (15 GB free with any Google account) and/or on a local or external drive.

## Install

**Status: in testing. Not released yet.** Once released it will be listed at [kernlux.com/apps/lifeboat](https://kernlux.com/apps/lifeboat/) and in the Omarchy Store. Until then, build it from this source, or download the package from [Releases](https://codeberg.org/kernlux/lifeboat/releases), check its checksum against the one shown on the release page (`sha256sum lifeboat-*.pkg.tar.zst`), then install the local file: `sudo pacman -U ./lifeboat-*.pkg.tar.zst`.

## What it does

| | |
|---|---|
| **Back up now** | Packs, compresses and encrypts your setup on your computer, then uploads to Google Drive and/or saves to a folder you choose. |
| **Automatic** | Daily or weekly, in the background (systemd user timer). Keeps the last N backups and deletes older ones. |
| **Restore** | Pick a backup from the list. Your current setup is saved first, so you can always go back. |
| **Clone** | A backup from your PC, restored on your laptop: same themes, keybindings, Hermes, apps. Monitor layout is left alone. |
| **Reinstall apps** | The backup records every app you installed; after a restore Lifeboat offers to reinstall the missing ones (pacman + AUR via yay). |
| **Encrypted** | AES-256-CBC with PBKDF2 (600 000 rounds) through OpenSSL, before anything leaves the machine. Lose the passphrase and nobody can open it, including us. |
| **Private** | Google scope is `drive.appdata` only: Lifeboat can't see your other Drive files. |

### What's inside a backup

- **Hermes agent**: `~/.hermes` (config, API keys, memory, skills, sessions, cron, plugins) and the desktop app's settings. The 2 GB Python environment is skipped; Hermes rebuilds it.
- **Omarchy desktop**: `~/.config` (Hyprland, Waybar, Walker, terminal, theme, keybindings, app settings), `~/.local/share` fonts/icons/themes/launchers. Browser profiles and caches are skipped.
- **Shell and dotfiles**: `.bashrc`, `.zshrc`, `.gitconfig`, `~/.local/bin`, …
- **SSH keys**: `~/.ssh`
- **Installed apps list**: `pacman -Qqe`, AUR packages marked
- **Extra folders** you add (projects, documents)

A `.lifeboat` file is a `tar | zstd | openssl enc` stream. Without the app:

```bash
openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -md sha256 -in x.lifeboat | tar --zstd -xv -C restore-dir
```

## Command line

```
lifeboat                     # the app
lifeboat backup              # back up now (asks for the passphrase)
lifeboat backup --local --out /mnt/usb
lifeboat list
lifeboat restore <file|drive-name> [--clone|--same]
lifeboat schedule daily|weekly|off
lifeboat signin | signout | status
```

## Build

```bash
makepkg -cf && sudo pacman -U lifeboat-*.pkg.tar.zst
bash tests/core_test.sh        # sandboxed backup/restore/clone/prune tests
```

Dependencies are all in Omarchy already: python, python-gobject, gtk4, libadwaita, tar, zstd, openssl.

---
Made by [Omarchy Store](https://omarchystore.com). "Omarchy" is a trademark of its owners; Lifeboat is an independent community tool.

## Disclaimer

Lifeboat is provided "as is", without warranty of any kind. A backup can only be opened with its passphrase; if you lose it, nobody can recover the data. Restoring or cloning replaces files in your home folder (a safety copy is made first, but you are responsible for checking the result). Google Drive is a Google LLC service; Lifeboat is not affiliated with Google or with the Omarchy project. To the fullest extent permitted by law, the authors and the Omarchy Store accept no liability for data loss, downtime or damage arising from the use of Lifeboat. See `LICENSE` (MIT).

## Building from source

The Google Drive sign-in needs a Google OAuth client file (`lifeboat/google-client.json`). It is not part of this repository; the released package ships it. Without it, backing up to a local or external drive still works.
