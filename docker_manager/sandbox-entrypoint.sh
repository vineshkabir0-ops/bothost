#!/bin/bash
# docker_manager/sandbox-entrypoint.sh
# Entrypoint for the sandbox container.
# Creates a non-root user with SSH access, then starts sshd.
# SSH password auth IS enabled here — but only for the isolated container,
# which has no access to the host VPS.

set -euo pipefail

# ── Create non-root user ──────────────────────────────────────────────────────
USER="${SSH_USER:-devuser}"
PASS="${SSH_PASS:-}"

if [ -z "$PASS" ]; then
    echo "[ERROR] SSH_PASS not set" >&2
    exit 1
fi

# Ensure username is safe (only alphanumeric + underscore)
if ! echo "$USER" | grep -qE '^[a-z][a-z0-9_]{2,31}$'; then
    echo "[ERROR] Invalid username: $USER" >&2
    exit 1
fi

# Never allow root or sudo users
if echo "$USER" | grep -qiE '^(root|sudo|admin|wheel|operator)$'; then
    echo "[ERROR] Forbidden username: $USER" >&2
    exit 1
fi

useradd -m -s /bin/bash "$USER"
echo "$USER:$PASS" | chpasswd

# ── Unset password from environment immediately ───────────────────────────────
unset SSH_PASS
unset PASS

# ── Harden SSH config inside container ───────────────────────────────────────
# Password auth allowed ONLY inside the container (not on host sshd_config)
mkdir -p /run/sshd
cat > /etc/ssh/sshd_config << 'EOF'
Port 22
Protocol 2
HostKey /etc/ssh/ssh_host_rsa_key
HostKey /etc/ssh/ssh_host_ecdsa_key
HostKey /etc/ssh/ssh_host_ed25519_key

PermitRootLogin no
PasswordAuthentication yes
PubkeyAuthentication yes
AuthorizedKeysFile .ssh/authorized_keys
ChallengeResponseAuthentication no
UsePAM yes
X11Forwarding no
PrintMotd yes
AcceptEnv LANG LC_*
Subsystem sftp /usr/lib/openssh/sftp-server

# Whitelist only our generated user
AllowUsers SANDBOX_USER
MaxAuthTries 3
MaxSessions 2
LoginGraceTime 30
ClientAliveInterval 60
ClientAliveCountMax 3
EOF

# Replace placeholder with actual username
sed -i "s/SANDBOX_USER/$USER/" /etc/ssh/sshd_config

# Generate host keys if missing
ssh-keygen -A

# Print MOTD
cat > /etc/motd << 'MOTD'
======================================================
  Temporary Sandbox Environment
  This container will be destroyed on expiry.
  No root access. No sudo. Isolated network.
======================================================
MOTD

echo "[entrypoint] Starting sshd as user: $USER"
exec /usr/sbin/sshd -D -e
