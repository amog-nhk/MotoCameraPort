"""Read-only comparison of roadstr source declarations. No downloads or device access."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from verify_snpe import LINK, PRIVATE

ROOT = Path(__file__).resolve().parents[1]
COMPONENTS = 'product/etc/sysconfig/roadstr-camera-components.xml'


def read(path):
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def destinations(text):
    # extract-utils accepts -source:destination;flags|pinned-hash.
    result = set()
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip().lstrip("-")
        if line:
            result.add(re.split(r"[;|]", line, 1)[0].split(":")[-1].strip())
    return result


def compare(device, common, private_snpe=False):
    files = {
        "roadstr/lineage_roadstr.mk": device / "lineage_roadstr.mk",
        "roadstr/device.mk": device / "device.mk",
        "roadstr/proprietary-files.txt": device / "proprietary-files.txt",
        "roadstr/lineage.dependencies": device / "lineage.dependencies",
        "sm8750-common/proprietary-files.txt": common / "proprietary-files.txt",
        "sm8750-common/common.mk": common / "common.mk",
    }
    texts = {k: read(v) for k, v in files.items()}
    product = texts["roadstr/lineage_roadstr.mk"]
    tables = {k: destinations(t) for k, t in texts.items() if k.endswith("proprietary-files.txt")}
    paths = set().union(*tables.values())
    payload = set(read(ROOT / "proprietary-files.txt").splitlines())
    payload.add(COMPONENTS)
    stock = json.loads(read(ROOT / "config/stock-files.json"))
    dep = json.loads(read(ROOT / "config/dependencies.json"))
    sensors = {r["path"].lstrip("/") for r in stock if "mot_roadstr_" in r["path"]}
    checks = {"vendor/bin/hw/vendor.qti.camera.provider-service_64",
              "vendor/etc/init/vendor.qti.camera.provider-service_64.rc",
              "vendor/etc/vintf/manifest/vendor.qti.camera.provider.xml"} | sensors
    for name, row in dep["native_resolution"].items():
        if (row["linked_by"] and not row["bundled"]
                and "/system/etc/public.libraries.txt" not in row["listed_in"]):
            checks.add("vendor/lib64/" + name)
    if private_snpe:
        checks.discard("vendor/lib64/libSNPE.so")
        payload.update((LINK, PRIVATE))
    blockers = []
    if not re.search(r"^PRODUCT_DEVICE\s*:?=\s*roadstr\s*$", product, re.M):
        blockers.append("Unexpected PRODUCT_DEVICE. This comparison is for roadstr only.")
    if "device/motorola/sm8750-common/common.mk" not in texts["roadstr/device.mk"]:
        blockers.append("Different common tree. Review the actual inherited platform.")
    if paths & payload:
        blockers.append("Existing payload ownership. Do not install duplicate modules.")
    if checks - paths:
        blockers.append("Some vendor paths are undeclared in these lists. Verify the staged ROM.")
    return {
        "scope": "Source declarations only. No runtime or binary compatibility verdict.",
        "snpe_provider": "app-specific (verify separately)" if private_snpe else "vendor",
        "source_sha256_lf": {k: hashlib.sha256(t.encode()).hexdigest() for k, t in texts.items()},
        "product_fingerprint_overrides": re.findall(r"BuildFingerprint=([^\s]+)", product),
        "payload_collisions": sorted(paths & payload),
        "provider_sensor_and_linkage_paths": {p: [k for k, v in tables.items() if p in v]
                                              for p in sorted(checks)},
        "unconfirmed_paths": sorted(checks - paths),
        "stock_reference_paths_also_declared": sorted(p["path"] for p in stock
            if not p["include_in_build"] and p["path"].lstrip("/") in paths),
        "review_items": blockers,
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--device", type=Path, default=Path("device/motorola/roadstr"))
    cli.add_argument("--private-snpe", action="store_true", help="Check proposed private paths instead of vendor SNPE")
    cli.add_argument("--common", type=Path, default=Path("device/motorola/sm8750-common"))
    args = cli.parse_args()
    try:
        result = compare(args.device, args.common, args.private_snpe)
    except OSError as exc:
        cli.error(str(exc))
    pinned = json.loads(read(ROOT / "config/lineage-roadstr.json"))
    if result["source_sha256_lf"] != pinned["source_sha256_lf"]:
        result["review_items"].append("Source files differ from the pinned review. Recheck changes.")
    print(json.dumps(result, indent=2))
    return 1 if result["review_items"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
