#!/bin/sh
# MR-0055: install the isolation of the Lean check provider in the reference sandbox (a WSL distribution). Run as root
# from the unpacked server folder:  HOOK_ROOT=/path/of/boot-hooks sh setup-check-sandbox.sh
# HOOK_ROOT is the sandbox's boot-hook runner: a folder with `boot.d/` and an executable `run-boot-hooks` that runs
# boot.d/*.sh as root at every start (default /usr/local/lib/boot-hooks; server/deploy.py passes this machine's).
# Idempotent. Approved on 23.11.2026 (gate 2): a user without network, and its nft rule.
#
# What it creates (and how to undo it, see the end):
#   user and group  mathrpg-check            (system account, no home, no login shell)
#   nft table       inet mathrpg_check       (drops every packet the user sends, loopback included)
#   cgroup          /sys/fs/cgroup/mathrpg-check  (memory 10 GiB, no swap, 256 processes)
#   boot hook       $HOOK_ROOT/boot.d/50-mathrpg-check.sh (the sandbox's run-boot-hooks runs boot.d after its rules)
#   wrapper         /usr/local/sbin/mathrpg-check-run (root; refuses unless the table and cgroup exist)
#   runner          /usr/local/lib/mathrpg-check/runner.py
#   sudo rule       /etc/sudoers.d/mathrpg-check: user `agent` may run the wrapper, with no arguments
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)

getent group mathrpg-check >/dev/null || groupadd --system mathrpg-check
getent passwd mathrpg-check >/dev/null || useradd --system --gid mathrpg-check --no-create-home \
    --home-dir /nonexistent --shell /usr/sbin/nologin mathrpg-check

install -d -m 0755 /usr/local/lib/mathrpg-check /opt/mathrpg-check /opt/mathrpg-check/envs
install -m 0644 "$HERE/runner.py" /usr/local/lib/mathrpg-check/runner.py

HOOK_ROOT=${HOOK_ROOT:-/usr/local/lib/boot-hooks}
HOOKS=$HOOK_ROOT/boot.d
[ -d "$HOOKS" ] && [ -x "$HOOK_ROOT/run-boot-hooks" ] || {
    echo "the sandbox's boot hooks are not installed in $HOOK_ROOT; update the sandbox first" >&2; exit 1; }
cat > "$HOOKS/50-mathrpg-check.sh.new" <<'EOF'
#!/bin/sh
# MR-0055 (MathRPG): at every start, run by the sandbox's run-boot-hooks as root: the network block and the cgroup of
# the check user. Installed by MathRPG-lean's server/setup-check-sandbox.sh; boot.d/README.md lists it.
uid=$(id -u mathrpg-check 2>/dev/null) || exit 0
nft -f - <<NFT
table inet mathrpg_check
delete table inet mathrpg_check
table inet mathrpg_check {
    chain output {
        type filter hook output priority -10; policy accept;
        meta skuid $uid counter drop
    }
}
NFT
CG=/sys/fs/cgroup/mathrpg-check
grep -qw memory /sys/fs/cgroup/cgroup.subtree_control || echo "+memory" > /sys/fs/cgroup/cgroup.subtree_control
grep -qw pids /sys/fs/cgroup/cgroup.subtree_control || echo "+pids" > /sys/fs/cgroup/cgroup.subtree_control
mkdir -p "$CG"
echo 10737418240 > "$CG/memory.max"
echo 0 > "$CG/memory.swap.max" 2>/dev/null || true
echo 256 > "$CG/pids.max"
true
EOF
chown root:root "$HOOKS/50-mathrpg-check.sh.new"
chmod 0755 "$HOOKS/50-mathrpg-check.sh.new"
mv -f "$HOOKS/50-mathrpg-check.sh.new" "$HOOKS/50-mathrpg-check.sh"

cat > /usr/local/sbin/mathrpg-check-run <<'EOF'
#!/bin/sh
# MR-0055: run one check as mathrpg-check. Started by the play server through sudo, with no arguments; the job is
# on stdin and never interpreted here. Fails closed when the isolation is missing.
set -eu
CG=/sys/fs/cgroup/mathrpg-check
nft list table inet mathrpg_check 2>/dev/null | grep -q "meta skuid $(id -u mathrpg-check) counter packets [0-9]* bytes [0-9]* drop" \
    || { echo '{"error": "isolation_missing", "detail": "nft table inet mathrpg_check"}'; exit 0; }
[ -f "$CG/memory.max" ] || { echo '{"error": "isolation_missing", "detail": "cgroup"}'; exit 0; }
echo $$ > "$CG/cgroup.procs"
cd /
exec /usr/bin/setpriv --reuid=mathrpg-check --regid=mathrpg-check --clear-groups --no-new-privs --reset-env -- \
    /usr/bin/timeout -k 5 300 /usr/bin/prlimit --as=25769803776 --core=0 --nofile=1024 -- \
    /usr/bin/python3 -I -B /usr/local/lib/mathrpg-check/runner.py
EOF
chmod 0755 /usr/local/sbin/mathrpg-check-run

printf 'agent ALL=(root) NOPASSWD: /usr/local/sbin/mathrpg-check-run ""\n' > /etc/sudoers.d/mathrpg-check.tmp
chmod 0440 /etc/sudoers.d/mathrpg-check.tmp
visudo -cf /etc/sudoers.d/mathrpg-check.tmp >/dev/null
mv /etc/sudoers.d/mathrpg-check.tmp /etc/sudoers.d/mathrpg-check

# The earlier hook (23.11) was appended to /etc/wsl.conf; take it out again, so wsl.conf belongs to the sandbox alone.
if grep -q "; /usr/local/sbin/mathrpg-check-boot" /etc/wsl.conf; then
    sed -i 's|; /usr/local/sbin/mathrpg-check-boot"$|"|' /etc/wsl.conf
fi
rm -f /usr/local/sbin/mathrpg-check-boot
grep -q "mathrpg-check" /etc/wsl.conf && { echo "/etc/wsl.conf still mentions mathrpg-check" >&2; exit 1; }

sh "$HOOKS/50-mathrpg-check.sh"
echo "mathrpg-check: user $(id -u mathrpg-check), table inet mathrpg_check, cgroup ready"

# Undo (as root): userdel mathrpg-check; nft delete table inet mathrpg_check; rmdir /sys/fs/cgroup/mathrpg-check;
# rm $HOOK_ROOT/boot.d/50-mathrpg-check.sh /usr/local/sbin/mathrpg-check-run /etc/sudoers.d/mathrpg-check;
# rm -r /usr/local/lib/mathrpg-check /opt/mathrpg-check.
