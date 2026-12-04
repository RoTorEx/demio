#!/bin/sh
set -eu
# All writes are staged until archive entries and both native versions pass.
install_root=${DEMIO_INSTALL_DIR:-"$HOME/.demio"}
archive=
version=
path_update=1
while [ "$#" -gt 0 ]; do
  case "$1" in
    --dir|--install-dir) install_root=${2:?missing install root}; shift 2 ;;
    --archive) archive=${2:?missing archive}; shift 2 ;;
    --version) version=${2:?missing version}; shift 2 ;;
    --no-path-update) path_update=0; shift ;;
    -h|--help)
      printf '%s\n' 'Usage: install.sh [--dir PATH] [--version VERSION | --archive PATH] [--no-path-update]'
      exit 0 ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done
[ "$(uname -s)" = Darwin ] && [ "$(uname -m)" = arm64 ] || { echo 'Demio 0.1 supports macOS Apple Silicon.' >&2; exit 1; }
command -v python3 >/dev/null || { echo 'Python 3 is required to verify the bundle.' >&2; exit 1; }
install_root=$(python3 -c 'import os,sys;print(os.path.abspath(os.path.expanduser(sys.argv[1])))' "$install_root")
stage=$(mktemp -d "${TMPDIR:-/tmp}/demio-install.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT HUP INT TERM
if [ -z "$archive" ]; then
  if [ -z "$version" ]; then
    latest_url=$(curl -fsSL -o /dev/null -w '%{url_effective}' https://github.com/RoTorEx/demio/releases/latest)
    version=${latest_url##*/v}
  fi
  python3 - "$version" <<'PYVERSION'
import re
import sys

number = r"(?:0|[1-9][0-9]*)"
if not re.fullmatch(rf"{number}\.{number}\.{number}(?:-(?:alpha|beta|rc)\.{number})?", sys.argv[1]):
    raise SystemExit("Invalid release version")
PYVERSION
  file="demio-v${version}-aarch64-apple-darwin.tar.gz"
  base="https://github.com/RoTorEx/demio/releases/download/v${version}"
  curl -fsSL "$base/$file" -o "$stage/$file"
  curl -fsSL "$base/$file.sha256" -o "$stage/$file.sha256"
  archive="$stage/$file"
fi
mkdir "$stage/bundle"
python3 - "$archive" "$stage/bundle" "$version" <<'PY'
import hashlib, pathlib, subprocess, sys, tarfile
source, destination, requested = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), sys.argv[3]
expected = pathlib.Path(str(source)+'.sha256').read_text().split()[0]
if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
    raise SystemExit('Archive checksum mismatch')
with tarfile.open(source) as bundle:
    entries = bundle.getmembers()
    if len(entries) != 5 or {m.name for m in entries} != {'demio','demio-overlay','demio-install.sh','VERSION','LICENSE'} or any(not m.isfile() for m in entries):
        raise SystemExit('Unexpected archive contents')
    for entry in entries:
        (destination/entry.name).write_bytes(bundle.extractfile(entry).read())
version = (destination/'VERSION').read_text().strip()
if requested and version != requested:
    raise SystemExit('Requested version does not match bundle')
for program in ('demio', 'demio-overlay'):
    binary = destination/program
    binary.chmod(0o755)
    if subprocess.check_output([str(binary),'--version'], text=True).strip() != f'{program} {version}':
        raise SystemExit('Native version mismatch')
PY
# Validate both consumers with disposable copies of settings before switching bin.
installed_version=$(cat "$stage/bundle/VERSION")
python3 - "$stage/bundle" "$install_root" <<'PYINSTALL'
import fcntl, os, pathlib, shutil, subprocess, sys, tempfile
source, root = map(pathlib.Path, sys.argv[1:])
root.mkdir(parents=True, exist_ok=True)
user_home = pathlib.Path.home()
conventional = root in (user_home/'.demio', user_home/'.toolbelt/demio')
legacy = pathlib.Path(os.environ.get('XDG_CONFIG_HOME', user_home/'.config'))/'demio'
config, notes = root/'config.toml', root/'speaker-notes.json'
marker = root/'.demio-install'

def has_entry(path):
    return path.exists() or path.is_symlink()

with (root/'.demio-install.lock').open('a') as lock, \
        tempfile.TemporaryDirectory(prefix='.install-', dir=root) as temporary:
    fcntl.flock(lock, fcntl.LOCK_EX)
    temporary = pathlib.Path(temporary)
    candidate, previous = temporary/'bin', temporary/'previous'
    shutil.copytree(source, candidate)
    if marker.is_symlink() or (marker.exists() and not marker.is_file()):
        raise SystemExit('Install marker must be a regular file')

    settings = temporary/'settings'
    settings.mkdir()
    staged_config, staged_notes = settings/config.name, settings/notes.name
    original_config = config.read_bytes() if config.exists() else None
    original_notes = notes.read_bytes() if notes.exists() else None
    for path in (config, notes):
        stored = legacy/path.name if conventional and not has_entry(path) else path
        if has_entry(stored):
            shutil.copy2(stored, settings/path.name)
    if not staged_config.exists():
        staged_config.write_text('theme = "calm"\n\n[channels]\n')
        staged_config.chmod(0o600)
    staged_env = dict(os.environ, DEMIO_HOME=str(settings), DEMIO_CONFIG=str(staged_config))
    for command in ('--overlay-settings', 'config'):
        subprocess.run([str(candidate/'demio'), command], env=staged_env, check=True,
                       stdout=subprocess.DEVNULL)

    if original_config != (config.read_bytes() if config.exists() else None):
        raise SystemExit('Configuration changed during verification. Retry the install.')
    if original_notes != (notes.read_bytes() if notes.exists() else None):
        raise SystemExit('Legacy preferences changed during verification. Retry the install.')
    for directory in ('demos', 'logs'):
        (root/directory).mkdir(exist_ok=True)

    staged_marker = temporary/marker.name
    needs_marker = not marker.exists()
    if needs_marker:
        staged_marker.touch()
    current = root/'bin'
    try:
        if has_entry(current):
            os.replace(current, previous)
        os.replace(candidate, current)
        if needs_marker:
            os.replace(staged_marker, marker)
        if staged_config.read_bytes() != original_config:
            os.replace(staged_config, config)
    except BaseException:
        if not candidate.exists():
            os.replace(current, candidate)
        if has_entry(previous):
            os.replace(previous, current)
        if needs_marker and not staged_marker.exists():
            marker.unlink()
        raise

    # Cleanup follows the successful switch and never removes user data.
    allowed = {'demio', 'demio-overlay', 'demio-install.sh', 'VERSION', 'LICENSE'}

    def owned_bundle(path):
        return (path.is_dir() and not path.is_symlink()
                and {p.name for p in path.iterdir()} == allowed
                and all(p.is_file() and not p.is_symlink() for p in path.iterdir()))

    try:
        if (original_notes is not None and not staged_notes.exists()
                and notes.exists() and notes.read_bytes() == original_notes):
            notes.unlink()
        elif original_notes is None and staged_notes.exists():
            os.replace(staged_notes, notes)
        versions = root/'versions'
        if versions.is_dir() and not versions.is_symlink() and all(map(owned_bundle, versions.iterdir())):
            shutil.rmtree(versions)
        legacy_root = user_home/'.x-cli-demio'
        if conventional and legacy_root.resolve() != root.resolve() and not legacy_root.is_symlink():
            versions = legacy_root/'versions'
            bundles = list(versions.iterdir()) if versions.is_dir() and not versions.is_symlink() else []
            if all(map(owned_bundle, bundles)):
                legacy_bin = legacy_root/'bin'
                if legacy_bin.is_symlink() and legacy_bin.resolve() in bundles:
                    legacy_bin.unlink()
                elif owned_bundle(legacy_bin):
                    shutil.rmtree(legacy_bin)
                if versions.is_dir() and not versions.is_symlink():
                    shutil.rmtree(versions)
                if legacy_root.is_dir() and not any(legacy_root.iterdir()):
                    legacy_root.rmdir()
    except OSError as error:
        print(f'Installed Demio. Legacy cleanup postponed: {error}', file=sys.stderr)
PYINSTALL
if [ "$path_update" = 1 ]; then
  python3 - "$install_root/bin" "$HOME/.zshrc" <<'PY' || printf '%s\n' 'Demio is installed. Add its bin directory to PATH manually.' >&2
import pathlib, shlex,sys
profile=pathlib.Path(sys.argv[2]); line='export PATH='+shlex.quote(sys.argv[1])+':"$PATH"'
text=profile.read_text() if profile.exists() else ''
legacy='export PATH='+shlex.quote(str(pathlib.Path.home()/'.x-cli-demio/bin'))+':"$PATH"'
text=text.replace(legacy,line)
profile.write_text(text)
if line not in text.splitlines():
    with profile.open('a') as stream: stream.write('\n# Demio CLI\n'+line+'\n')
PY
fi
printf 'Installed Demio %s at %s/bin/demio\n' "$installed_version" "$install_root"
printf 'Open a new terminal, then run: demio help\n'
