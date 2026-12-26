#!/usr/bin/env python3
"""Stage and validate an Apple Dictionary bundle before an atomic install."""
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import plistlib
import stat
import subprocess
import sys
import tempfile


def require_real_dir(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f'Expected a real directory: {path}')


def manifest(path, identity):
    require_real_dir(path)
    files = {}
    for root, dirs, names in os.walk(path, followlinks=False):
        for name in dirs + names:
            item = Path(root) / name
            mode = item.lstat().st_mode
            if not (stat.S_ISDIR(mode) or stat.S_ISREG(mode)):
                raise ValueError(f'Unexpected nonregular bundle item: {item}')
            if stat.S_ISREG(mode):
                sha = hashlib.sha256()
                with item.open('rb') as f:
                    for block in iter(lambda: f.read(1024 * 1024), b''):
                        sha.update(block)
                files[str(item.relative_to(path))] = (item.stat().st_size, sha.hexdigest())
    required = ('Body.data', 'KeyText.index', 'KeyText.data', 'EntryID.index', 'EntryID.data')
    for item in required:
        if files.get('Contents/Resources/' + item, (0,))[0] <= 0:
            raise ValueError(f'Missing or empty compiled artifact: {item}')
    with (path / 'Contents/Info.plist').open('rb') as f:
        if plistlib.load(f).get('CFBundleIdentifier') != identity:
            raise ValueError('Bundle identifier does not match the requested dictionary.')
    return files


def rename(source, dest, flag):
    libc = ctypes.CDLL(None, use_errno=True)
    op = libc.renamex_np
    op.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
    op.restype = ctypes.c_int
    if op(os.fsencode(source), os.fsencode(dest), flag):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(dest))


def install(bundle, name, identity):
    if bundle.name != name + '.dictionary':
        raise ValueError(f'Expected {name}.dictionary')
    dest_root = Path.home() / 'Library/Dictionaries'
    dest = dest_root / bundle.name
    if bundle.resolve() == dest.resolve():
        raise ValueError('Source is the installed bundle; use a separate reviewed build.')
    before = manifest(bundle, identity)
    dest_root.mkdir(parents=True, exist_ok=True)
    require_real_dir(dest_root)
    backups = dest_root / '.dictionary-backups'
    backups.mkdir(mode=0o700, exist_ok=True)
    require_real_dir(backups)
    lock = os.open(backups / '.install.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        identity_before = None
        if dest.exists() or dest.is_symlink():
            require_real_dir(dest)
            if bundle.samefile(dest):
                raise ValueError('Source aliases the installed bundle.')
            st = dest.lstat()
            identity_before = (st.st_dev, st.st_ino)
        stage = Path(tempfile.mkdtemp(prefix='dictionary-', dir=backups))
        # ditto preserves bundle attributes; no active destination changes until the copy passes.
        try:
            subprocess.run(['/usr/bin/ditto', str(bundle), str(stage)], check=True)
            if manifest(stage, identity) != before or manifest(bundle, identity) != before:
                raise ValueError('Source or staged bytes changed during the copy.')
            if identity_before is not None:
                require_real_dir(dest)
                st = dest.lstat()
                if (st.st_dev, st.st_ino) != identity_before:
                    raise ValueError('Installed bundle changed while preparing the replacement.')
                # RENAME_SWAP is atomic on the same volume; old bundle becomes a recoverable backup.
                rename(stage, dest, 0x00000002)
                print(f'Previous dictionary retained at: {stage}')
            else:
                rename(stage, dest, 0x00000004)  # RENAME_EXCL: never replace an unexpected arrival.
        except Exception:
            print(f'Installation stopped; staged files retained at {stage}', file=sys.stderr)
            raise
    finally:
        os.close(lock)
    print(f'Installed {dest}. Open Dictionary Settings and enable the dictionary.')
    if os.environ.get('DICT_INSTALL_NO_OPEN') != '1':
        subprocess.run(['/usr/bin/open', '-a', 'Dictionary'], check=False)


if __name__ == '__main__':
    try:
        install(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
    except (OSError, ValueError, subprocess.SubprocessError, IndexError) as error:
        print(f'ERROR: {error}', file=sys.stderr)
        sys.exit(1)
