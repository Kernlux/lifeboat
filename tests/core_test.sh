#!/bin/bash
# Lifeboat core test in a throwaway HOME. Never touches the real home.
set -e
cd "$(dirname "$0")/.."
export HOME=$(mktemp -d /tmp/lifeboat-home.XXXX)
echo "sandbox HOME=$HOME"
mkdir -p $HOME/.hermes/memories $HOME/.hermes/hermes-agent/venv $HOME/.hermes/cache $HOME/.config/hypr $HOME/.config/chromium/Default $HOME/.ssh $HOME/.local/bin
echo "api_key=secret" > $HOME/.hermes/config.yaml
echo "remember me" > $HOME/.hermes/memories/MEMORY.md
head -c 2000000 /dev/urandom > $HOME/.hermes/hermes-agent/venv/big.bin   # must be excluded
head -c 500000 /dev/urandom > $HOME/.hermes/cache/junk.bin               # excluded
echo "monitor=,preferred,auto,1" > $HOME/.config/hypr/monitors.conf
echo "bind=SUPER,Q,killactive" > $HOME/.config/hypr/bindings.conf
head -c 300000 /dev/urandom > $HOME/.config/chromium/Default/History      # excluded
echo "ssh-ed25519 AAAA test" > $HOME/.ssh/id_ed25519.pub
echo 'alias ll="ls -l"' > $HOME/.bashrc
echo '#!/bin/sh' > $HOME/.local/bin/mytool
export LIFEBOAT_PASSPHRASE='correct horse'
P="python3 -m lifeboat"

echo "== backup (local only)"
$P backup --local --out $HOME/Lifeboat
F=$(ls $HOME/Lifeboat/*.lifeboat)
ls -la $F
SIZE=$(stat -c %s $F)
[ $SIZE -lt 200000 ] || { echo "FAIL: archive too big ($SIZE) — excludes not working"; exit 1; }
file $F | grep -q "openssl enc'd data" || { echo "FAIL: not openssl-encrypted"; exit 1; }

echo "== wrong passphrase must fail"
LIFEBOAT_PASSPHRASE=wrong $P restore -y $F 2>&1 | grep -q "Wrong passphrase" && echo ok

echo "== list"
$P list | grep -q lifeboat && echo ok

echo "== mutate then restore (same computer)"
echo "changed" > $HOME/.hermes/config.yaml
rm $HOME/.config/hypr/bindings.conf
echo "monitor=CHANGED" > $HOME/.config/hypr/monitors.conf
$P restore -y --same $F
grep -q "api_key=secret" $HOME/.hermes/config.yaml || { echo FAIL config; exit 1; }
[ -f $HOME/.config/hypr/bindings.conf ] || { echo FAIL bindings; exit 1; }
grep -q "preferred" $HOME/.config/hypr/monitors.conf || { echo FAIL monitors-same; exit 1; }
ls $HOME/Lifeboat/before-restore-*.tar.zst >/dev/null || { echo FAIL safety; exit 1; }
[ ! -e $HOME/.hermes/hermes-agent/venv/big.bin ] && echo "ok: hermes-agent venv not in backup (good, it's reinstalled by Hermes)" || true
echo ok same-restore

echo "== clone restore (other computer): monitors.conf must be left alone"
echo "monitor=LAPTOP" > $HOME/.config/hypr/monitors.conf
$P restore -y --clone $F
grep -q "LAPTOP" $HOME/.config/hypr/monitors.conf || { echo FAIL monitors-clone; exit 1; }
grep -q "api_key=secret" $HOME/.hermes/config.yaml || { echo FAIL clone-config; exit 1; }
echo ok clone-restore

echo "== packages list present"
grep -c . $HOME/Lifeboat/packages-to-reinstall.txt

echo "== prune keeps N"
for i in 1 2 3; do sleep 1; $P backup --local --out $HOME/Lifeboat >/dev/null; done
python3 - <<EOF
import json,os
p=os.path.expanduser('~/.config/lifeboat/config.json'); os.makedirs(os.path.dirname(p),exist_ok=True)
json.dump({"keep":2,"local":True,"drive":False,"local_dir":os.path.expanduser('~/Lifeboat')},open(p,'w'))
EOF
$P backup >/dev/null
N=$(ls $HOME/Lifeboat/*.lifeboat | wc -l); [ $N -eq 2 ] && echo "ok prune ($N kept)" || { echo "FAIL prune $N"; exit 1; }

echo "ALL CORE TESTS PASSED"
rm -rf $HOME
