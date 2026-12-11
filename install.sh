#!/usr/bin/env bash
set -euo pipefail

APP=genesys
APP_HOME="$HOME/.${APP}"
INSTALL_DIR="$APP_HOME/bin"
APP_DIR="$APP_HOME/app"
SOURCE_DIR="$APP_DIR/source"
VENV_DIR="$APP_HOME/venv"
PUBLIC_BIN_DIR="$HOME/.local/bin"
PUBLIC_LAUNCHER="$PUBLIC_BIN_DIR/${APP}"
SYSTEMD_USER_DIR="$HOME/.config/systemd/user"
GENESYS_SERVICE="$SYSTEMD_USER_DIR/genesys.service"
GENESYS_TIMER="$SYSTEMD_USER_DIR/genesys.timer"
GENESYS_ALERT_SERVICE="$SYSTEMD_USER_DIR/genesys-alert@.service"
HOME_SNAPSHOT_SERVICE="$SYSTEMD_USER_DIR/genesys-home-snapshot.service"
HOME_SNAPSHOT_TIMER="$SYSTEMD_USER_DIR/genesys-home-snapshot.timer"
ALERTED_UNITS=(genesys genesys-home-snapshot nebula-sql-backup gdrive)
NETWORKED_UNITS=(genesys nebula-sql-backup gdrive)


usage() {
  cat <<EOF
${APP} Installer

Usage: install.sh <command>

Commands:
  help                       Show this help and exit
  version                    Print the version from $HOME/OpenSource/genesys
  upgrade                    Pull $HOME and reinstall from that checkout
  from <path>                Install from a local checkout or source bundle

EOF
}

requested_version=${VERSION:-}
show_latest=false
upgrade=false
no_modify_path=false
binary_path=""
latest_version_cache=""

print_message() {
  local level=$1
  local message=$2
  printf '%b\n' "$message"
}

die() {
  print_message error "$1"
  exit 1
}

installed_command_path() {
  if command -v "${APP}" >/dev/null 2>&1; then
    command -v "${APP}"
    return 0
  fi
  if [[ -x "${INSTALL_DIR}/${APP}" ]]; then
    printf '%s\n' "${INSTALL_DIR}/${APP}"
    return 0
  fi
  if [[ -x "${PUBLIC_LAUNCHER}" ]]; then
    printf '%s\n' "${PUBLIC_LAUNCHER}"
    return 0
  fi
  return 1
}

read_installed_version() {
  local installed_cmd
  installed_cmd="$(installed_command_path)" || return 0
  "$installed_cmd" version 2>/dev/null || true
}

extract_source() {
  local src_path="$1"
  local out_dir="$2"

  rm -rf "$out_dir"
  mkdir -p "$out_dir"

  if [[ -d "$src_path" ]]; then
    cp -R "$src_path"/. "$out_dir"/
  else
    command -v tar >/dev/null 2>&1 || die "'tar' is required but not installed."
    tar -xzf "$src_path" -C "$tmp_dir"
    local extracted
    extracted="$(find "$tmp_dir" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
    [[ -n "$extracted" ]] || die "Failed to extract source bundle"
    cp -R "$extracted"/. "$out_dir"/
  fi

  rm -rf "$out_dir/.git" "$out_dir/.ruff_cache" "$out_dir/.pytest_cache"
  find "$out_dir" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
}

# require_release refuses a checkout that is not a release of the commit it
# has checked out: the tree is clean, untracked files included, and HEAD is
# on the branch's upstream. Genesys keeps __version__ in _version.py, which
# c3po version check does not read, so the installer checks this itself.
require_release() {
  local checkout=$1
  command -v git >/dev/null 2>&1 || die "'git' is required to check ${checkout}."
  [[ -z "$(git -C "$checkout" status --porcelain --untracked-files=normal 2>/dev/null)" ]] ||
    die "${checkout} has uncommitted changes; commit and push before you install"
  git -C "$checkout" merge-base --is-ancestor HEAD '@{u}' 2>/dev/null ||
    die "${checkout} is not on its upstream; push it before you install"
}

existing_public_launcher_is_managed() {
  [[ -f "$PUBLIC_LAUNCHER" ]] || return 1
  grep -Fq "# Managed by genesys installer local-bin launcher" "$PUBLIC_LAUNCHER"
}

write_public_launcher() {
  if [[ -e "$PUBLIC_LAUNCHER" && ! -L "$PUBLIC_LAUNCHER" && ! -f "$PUBLIC_LAUNCHER" ]]; then
    die "Refusing to overwrite non-file launcher: $PUBLIC_LAUNCHER"
  fi

  if [[ -L "$PUBLIC_LAUNCHER" ]]; then
    local resolved
    resolved="$(readlink -f "$PUBLIC_LAUNCHER" 2>/dev/null || true)"
    if [[ "$resolved" != "${INSTALL_DIR}/${APP}" ]]; then
      die "Refusing to overwrite existing symlink launcher: $PUBLIC_LAUNCHER"
    fi
  elif [[ -f "$PUBLIC_LAUNCHER" ]] && ! existing_public_launcher_is_managed; then
    die "Refusing to overwrite existing launcher: $PUBLIC_LAUNCHER"
  fi

  mkdir -p "$PUBLIC_BIN_DIR"
  # The home repo tracks these same bytes at .local/bin/genesys so a fresh
  # checkout runs Genesys before any install. This heredoc is the source;
  # change both together or the install leaves the home repo dirty.
  cat > "${PUBLIC_LAUNCHER}" <<EOF
#!/usr/bin/env bash
# Managed by genesys installer local-bin launcher
set -euo pipefail
if [[ -x "\${HOME}/.genesys/venv/bin/python" && -f "\${HOME}/.genesys/app/source/main.py" ]]; then
  exec "\${HOME}/.genesys/venv/bin/python" "\${HOME}/.genesys/app/source/main.py" "\$@"
fi
exec /usr/bin/python3 "\${HOME}/OpenSource/genesys/main.py" "\$@"
EOF
  chmod 755 "${PUBLIC_LAUNCHER}"
}

write_systemd_user_units() {
  # Genesys no longer tracks the machine or snapshots /home.
  :
}

activate_systemd_user_units() {
  [[ "${GENESYS_INSTALL_ACTIVATE_SYSTEMD:-1}" == "1" ]] || return 0
  command -v systemctl >/dev/null 2>&1 || return 0
  systemctl --user daemon-reload >/dev/null 2>&1 || return 0
  systemctl --user disable --now genesys.timer genesys-home-snapshot.timer >/dev/null 2>&1 || true
  systemctl --user reset-failed genesys.service >/dev/null 2>&1 || true
}

finalize_install() {
  write_public_launcher
  write_systemd_user_units
  activate_systemd_user_units
}

print_manual_shell_steps() {
  local printed=false
  if [[ ":$PATH:" != *":$PUBLIC_BIN_DIR:"* ]]; then
    print_message info "Manually add to ~/.bashrc if needed: export PATH=$PUBLIC_BIN_DIR:\$PATH"
    printed=true
  fi
  if [[ "$printed" == "true" ]]; then
    print_message info "Reload your shell: source ~/.bashrc"
  fi
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    help)
      usage
      exit 0
      ;;
    version)
      if [[ -n "${2:-}" && "${2:0:1}" != "-" ]]; then
        requested_version="${2#v}"
        shift 2
      else
        show_latest=true
        shift
      fi
      ;;
    upgrade)
      upgrade=true
      shift
      ;;
    from)
      [[ -n "${2:-}" ]] || { echo "Error: from requires a path"; exit 1; }
      binary_path="$2"
      shift 2
      ;;

    *)
      echo "unknown installer command: $1" >&2
      exit 1
      ;;
  esac
done

source_checkout() {
  printf '%s\n' "$HOME/OpenSource/genesys"
}

source_version() {
  local version_file
  version_file="$(source_checkout)/_version.py"
  [[ -f "$version_file" ]] || die "Genesys source is missing at $(source_checkout). Pull the home repo at \$HOME."
  python3 - "$version_file" <<'PY'
import pathlib, re, sys
text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
match = re.search(r'(?m)^__version__\s*=\s*["\']([^"\']+)["\']', text)
if not match:
    raise SystemExit(1)
print(match.group(1))
PY
}

if $show_latest; then
  [[ "$upgrade" == false && -z "$binary_path" && -z "$requested_version" ]] || \
    die "version cannot be combined with other installer commands"
  source_version
  exit 0
fi

if $upgrade; then
  [[ -z "$binary_path" ]] || die "upgrade cannot be used with from"
  [[ -z "$requested_version" ]] || die "upgrade cannot be combined with version <version>"
  command -v git >/dev/null 2>&1 || die "'git' is required to pull the home repo."
  git -C "$HOME" pull --ff-only
  binary_path="$(source_checkout)"
fi

if [[ -z "$binary_path" ]]; then
  die "Pull the home repo at \$HOME, then run: $HOME/OpenSource/genesys/install.sh from $HOME/OpenSource/genesys"
fi

command -v python3 >/dev/null 2>&1 || { print_message error "'python3' is required but not installed."; exit 1; }
mkdir -p "$INSTALL_DIR" "$APP_DIR"
tmp_dir="${TMPDIR:-/tmp}/${APP}_install_$$"
rm -rf "$tmp_dir"
mkdir -p "$tmp_dir"
trap 'rm -rf "$tmp_dir"' EXIT

if [[ -n "$binary_path" ]]; then
  [[ -e "$binary_path" ]] || { print_message error "Local path not found: $binary_path"; exit 1; }
  [[ ! -d "$binary_path" ]] || require_release "$binary_path"
  print_message info "\nInstalling ${APP} from local path: ${binary_path}"
  extract_source "$binary_path" "$SOURCE_DIR"
fi

[[ -f "${SOURCE_DIR}/main.py" ]] || die "Source bundle missing main.py"
[[ -f "${SOURCE_DIR}/_version.py" ]] || die "Source bundle missing _version.py"


python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --disable-pip-version-check -U pip >/dev/null
if [[ -f "${SOURCE_DIR}/requirements.txt" ]]; then
  "$VENV_DIR/bin/pip" install --disable-pip-version-check -r "${SOURCE_DIR}/requirements.txt" >/dev/null
fi

cat > "${INSTALL_DIR}/${APP}" <<EOF
#!/usr/bin/env bash
set -euo pipefail

exec "${VENV_DIR}/bin/python" "${SOURCE_DIR}/main.py" "\$@"
EOF
chmod 755 "${INSTALL_DIR}/${APP}"

finalize_install

print_manual_shell_steps
print_message info "Run: ${APP} help"
