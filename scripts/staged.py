"""Read a staged product directory or the relevant part of a target-files ZIP."""
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
import ntpath
import shutil
import stat
import tempfile
import zipfile
from verify_snpe import LINK, PRIVATE

PARTITIONS = ('system', 'vendor', 'product', 'system_ext', 'odm')
VENDOR_FILES = {
    'vendor/bin/hw/vendor.qti.camera.provider-service_64',
    'vendor/etc/public.libraries.txt',
    'vendor/lib64/libSNPE.so',
    'vendor/lib64/libcdsprpc.so',
    'vendor/lib64/libarcsoft_qnnhtp.so',
}


def reserved_name(name):
    if hasattr(ntpath, 'isreserved'):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()


def normalize(name):
    parts = name.split('/')
    if len(parts) < 2 or parts[0].lower() not in PARTITIONS:
        return None
    if any(not s or s in ('.', '..') or '\\' in s or '\x00' in s or ':' in s or s.endswith((' ', '.'))
           or reserved_name(s) for s in parts):
        raise ValueError('Invalid path in target-files archive: ' + name)
    parts[0] = parts[0].lower()
    if parts[:2] == ['system', 'system']:
        del parts[0]
    if len(parts) > 2 and parts[0] == 'system' and parts[1] in ('product', 'system_ext', 'vendor'):
        del parts[0]
    return '/'.join(parts)


def selected(path, required):
    if path in required or path in VENDOR_FILES or path.endswith(('/build.prop', '.apk')):
        return True
    if path.endswith('.xml') and any(folder in path for folder in
                                     ('/etc/vintf/', '/etc/sysconfig/', '/etc/permissions/')):
        return True
    return path.startswith('vendor/lib64/camera/') and 'mot_roadstr_' in path


@contextmanager
def staged_product(source, required, scratch=None, private_snpe=False):
    """Do not mount images, extract symlinks, or run any code in the archive."""
    if source.is_dir():
        link, lib = source / LINK, source / PRIVATE
        if private_snpe:
            if not link.is_symlink() or link.readlink().as_posix() != '/' + PRIVATE:
                raise ValueError('Incorrect app-local SNPE link')
            if lib.is_symlink() or not lib.is_file():
                raise ValueError('Missing regular SNPE provider')
        elif any(p.is_symlink() or p.exists() for p in (link, lib)):
            raise ValueError('Unexpected app-local SNPE path')
        yield source
        return
    if not source.is_file() or not zipfile.is_zipfile(source):
        raise ValueError('Provide a staged product directory or an Android target-files ZIP')
    with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory(dir=scratch) as temp:
        root = Path(temp).resolve()
        plan = {}
        seen = set()
        total = 0
        for entry in archive.infolist():
            if entry.is_dir():
                continue
            path = normalize(entry.orig_filename)
            symlink = stat.S_ISLNK(entry.external_attr >> 16)
            if path in (LINK, PRIVATE):
                if not private_snpe or path in seen:
                    raise ValueError('Unexpected or duplicate app-local SNPE path')
                seen.add(path)
                if path == LINK:
                    expected = ('/' + PRIVATE).encode()
                    if not symlink or entry.file_size != len(expected) or archive.read(entry) != expected:
                        raise ValueError('Incorrect app-local SNPE link')
                    continue
                if symlink or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG):
                    raise ValueError('Expected regular SNPE provider')
            if symlink:
                continue
            if not path or (path != PRIVATE and not selected(path, required)):
                continue
            target = root / path
            if not target.resolve().is_relative_to(root) or target in plan:
                raise ValueError('Duplicate or invalid target-files path: ' + path)
            plan[target] = entry
            total += entry.file_size
        if private_snpe and seen != {LINK, PRIVATE}:
            raise ValueError('Missing private SNPE provider or link')
        if not any((root / 'system') in p.parents for p in plan):
            raise ValueError('Expected unpacked SYSTEM entries. An OTA payload or image ZIP is insufficient.')
        if total > 24 * 1024**3 or total + 128 * 1024**2 > shutil.disk_usage(root).free:
            raise ValueError('Insufficient scratch space or over 24 GiB of selected files. Use a staged directory.')
        for path, entry in plan.items():
            path.parent.mkdir(exist_ok=True, parents=True)
            with archive.open(entry) as source_file, path.open('xb') as target_file:
                shutil.copyfileobj(source_file, target_file, 1024 * 1024)
        yield root
