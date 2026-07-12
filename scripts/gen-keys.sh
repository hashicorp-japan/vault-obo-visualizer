#!/usr/bin/env bash
# Generate a demo RSA keypair used by the mock IdP to sign JWTs (RS256).
# The public key is registered with Vault's JWT auth method so Vault can
# actually verify the tokens the broker issues.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
KEYS_DIR="$REPO_ROOT/keys"
PRIV="$KEYS_DIR/idp_private.pem"
PUB="$KEYS_DIR/idp_public.pem"

mkdir -p "$KEYS_DIR"

if [[ -f "$PRIV" && -f "$PUB" ]]; then
  echo "[gen-keys] keys already exist at $KEYS_DIR (skip)"
  exit 0
fi

echo "[gen-keys] generating RSA-2048 keypair..."
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$PRIV" 2>/dev/null
openssl rsa -in "$PRIV" -pubout -out "$PUB" 2>/dev/null
chmod 600 "$PRIV"
echo "[gen-keys] wrote:"
echo "  private: $PRIV"
echo "  public : $PUB"
