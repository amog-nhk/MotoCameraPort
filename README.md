# MotoCameraPort for Motorola Edge 70

[Integration guide](docs/integration.md) · [Android repo manifest](config/motocamera.xml) · [Compatibility report](docs/compatibility.md) · [LineageOS source review](docs/lineage-roadstr.md) · [Contributing](CONTRIBUTING.md)

MotoCameraPort lets Android ROM developers integrate the original signed Moto Camera 5 app into an AOSP product through Soong and product Make. The target is the **Motorola Edge 70 India (XT2601-4, roadstr)**.

**Experimental source integration.** No full ROM build or hardware test has been completed. The stock SNPE library has an unresolved interface mismatch. The repository contains source, extraction tools and verification data. It includes no Motorola APK, Qualcomm runtime, firmware or flashable installer.

## Compatibility

| Component | Status |
| --- | --- |
| Target | ARM64 Android 17, system SDK 37 and vendor SDK 35 |
| Camera donor | Motorola RETIN `A171WRH.35-24`, Moto Camera 5 `10.0.44.46` |
| LineageOS 24.0 | Official roadstr and sm8750-common source lists reviewed. Both example patches passed a dry run. |
| AOSP, LineageOS, crDroid and Evolution X | Presigned APK and manifest checks passed on the reviewed platform sources. |
| SNPE | Stock vendor runtime matches 0 of 44 required C++ symbols. A separate [experimental provider](docs/snpe.md) matches 44 of 44 in static analysis. |
| Runtime | Preview, capture, lens switching, HDR, Night Vision, portrait, video and stability remain unverified. |

The LineageOS device documentation specifies Android 16 firmware. The Android 17 camera donor is used only for offline extraction. Preserve the ROM's existing hardware stack and keep its current camera installed.

## Add to a ROM

From the Android source root, clone this project into the expected path or use the [local manifest](config/motocamera.xml).

```sh
git clone --branch main https://github.com/amog-nhk/MotoCameraPort.git vendor/motorola/motocamera
```

**Prepare the camera files before building.** A fresh checkout has no `proprietary/` directory. If Make reports a missing `com.motorola.camera5.roadstr.xml`, restore the full set of six files. From the ROM root, use your own private input TAR or follow the [firmware ZIP instructions](docs/integration.md#3-prepare-the-six-inputs).

```sh
MC=vendor/motorola/motocamera
python3 "$MC/scripts/extract.py" /path/to/roadstr-camera-inputs-A171WRH.35-24.tar
python3 "$MC/scripts/check.py"
```

The TAR must contain the six original files under `proprietary/`. The restore checks every path, size and SHA-256 digest. It needs Python 3.11+ and no pip packages. Keep the TAR private. Repeat preparation on every clean build host.

Follow the **[step-by-step integration guide](docs/integration.md)** to check the clean product and review any conflicts. The standard integration then adds one line to the roadstr product makefile.

```make
$(call inherit-product, vendor/motorola/motocamera/motocamera.mk)
```

The [Soong modules](Android.bp) install the original privileged product app, three stock product XML files, the Motorola signature DEX library and its registration. A [single-display rule](config/roadstr-camera-components.xml) disables only the redundant cover-display camera alias. The APK retains its signing identity and 44 embedded ARM64 libraries.

## Check the source without firmware

Run these commands from the repository root with Python 3.11+, Git and GNU Make.

```sh
python3 -B scripts/source.py
python3 -B -m unittest discover -s tests -v
```

For a standalone Git clone, use `python3 -B scripts/source.py --index` to check the tracked paths and bytes. The [GitHub Actions workflow](.github/workflows/verify.yml) runs the public source checks without proprietary inputs.

## Developer reference

- [Firmware evidence and APK signature](docs/analysis.md)
- [Stock file inventory and SHA-256 digests](config/stock-files.json)
- [Java and native dependencies](config/dependencies.json)
- [SNPE symbol comparison](config/snpe-abi.json)
- [Project scope and safety checks](MASTER_INSTRUCTIONS.md)
- [Source packaging and issue reporting](CONTRIBUTING.md)

Keep `proprietary/` and `reference/` private. No project-wide source license has been selected. This repository grants no rights to redistribute third-party binaries.
