#!/usr/bin/env bash
set -euo pipefail

git -C "$HOME" pull --ff-only
exec "$HOME/OpenSource/genesys/install.sh" from "$HOME/OpenSource/genesys"
