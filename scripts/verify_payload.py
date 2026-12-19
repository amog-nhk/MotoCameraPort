"""Verify the OEM payload and the exact APK library contract before installing grants."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

GRANTS = "privapp-permissions-com.motorola.camera5.xml"
REQUIRED = ["com.motorola.motosignature"]
OPTIONAL = ["moto-settings", "moto-core_services", "androidx.window.extensions", "androidx.window.sidecar"]


def verify_badging(text):
    # Match the first occurrence of each entry, in manifest order, like AOSP.
    def names(prefix):
        return list(dict.fromkeys(re.findall(r"^" + prefix + r":'([^']+)'\s*$", text, re.M)))

    if not re.search(r"^package: name='com\.motorola\.camera5' ", text, re.M):
        raise ValueError("wrong package, expected com.motorola.camera5")
    if names("uses-library") != REQUIRED or names("uses-library-not-required") != OPTIONAL:
        raise ValueError("unexpected required or optional library order in MotCamera5")
    if names("sdkVersion") != ["35"] or names("targetSdkVersion") != ["35"]:
        raise ValueError("unexpected min/target SDK for the reviewed stock APK")


def verify_payload(files, aapt2=None):
    by_name = {p.name: p for p in files}
    if len(by_name) != len(files):
        raise ValueError("ambiguous input basename")
    manifest = by_name.pop("stock-files.json")
    rows = [row for row in json.loads(manifest.read_text(encoding="utf8")) if row["include_in_build"]]
    expected = {Path(row["path"]).name: row for row in rows}
    if len(expected) != 6 or set(expected) != set(by_name):
        raise ValueError("unexpected module input set, check Android.bp against stock-files.json")
    for name, row in expected.items():
        digest = hashlib.sha256()
        with by_name[name].open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != row["sha256"]:
            raise ValueError("wrong SHA-256 for " + name + ". Re-extract the reviewed stock firmware.")
    if aapt2:
        output = subprocess.check_output([str(aapt2), "dump", "badging", str(by_name["MotCamera5.apk"])])
        verify_badging(output.decode("utf8").replace("\r\n", "\n"))
    return by_name[GRANTS].read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aapt2", required=True)
    parser.add_argument("output", type=Path)
    parser.add_argument("inputs", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        data = verify_payload(args.inputs, args.aapt2)
        args.output.write_bytes(data)
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit("MotoCameraPort: " + str(exc))
