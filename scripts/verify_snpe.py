"""Build-time SHA-256 gate for the opt-in, app-specific SNPE experiment."""
import hashlib
import sys
from pathlib import Path

DIGEST = '794da0eaef843c6c4b42ae1487aaecb8f798f0ca883774d2996f7b26661d726a'
CPP_DIGEST = '4397241b4bd20a8e579bfb41d21107857e12985f6a01ca0c2a5f83380d1270b4'
PRIVATE = 'product/lib64/motocamera/libSNPE.so'
LINK = 'product/priv-app/MotCamera5/lib/arm64/libSNPE.so'


def verified(path, cpp=False):
    size, digest = (1292904, CPP_DIGEST) if cpp else (7669368, DIGEST)
    if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
        raise ValueError('Expected the reviewed regular ARM64 SNPE file at ' + str(path))
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('Unreviewed SNPE SHA-256 at ' + str(path))
    return data


if __name__ == '__main__':
    cpp = sys.argv[1] == '--cpp'
    source, output = map(Path, sys.argv[2:] if cpp else sys.argv[1:])
    output.write_bytes(verified(source, cpp))
