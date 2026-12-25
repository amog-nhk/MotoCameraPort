# Integrate Moto Camera 5 into a roadstr ROM

This guide is for ROM builders working on **Motorola Edge 70 India, XT2601-4**. The target is ARM64 Android 17, SDK 37. The port uses the original signed Motorola APK, a required Java library and matching XML files. The ROM supplies the camera provider, HAL, sensor tuning and vendor policy.

**Build status** — The source and host checks have been exercised. A complete product build, runtime loading, image quality and stability still need validation. Keep Aperture or your existing camera installed throughout development.

## 1. Prepare a baseline

Use a Linux build environment with a synced ROM tree, a working roadstr product, matching vendor files, Git, GNU Make, Python 3.11+ with venv and Android SDK Build Tools. Put `aapt2` on PATH. Allow at least 23 GiB of additional temporary space when extracting the full firmware ZIP.

Before adding this repository, build the unmodified product. Save its **target-files ZIP** outside the build output tree. A staged product directory also works if it stays unchanged. The checker needs expanded SYSTEM, PRODUCT and VENDOR files. A flashable OTA or a ZIP containing only images is insufficient.

For [LineageOS 24.0](lineage-roadstr.md), compare the official [roadstr](https://github.com/LineageOS/android_device_motorola_roadstr/tree/lineage-24.0) and [sm8750-common](https://github.com/LineageOS/android_device_motorola_sm8750-common/tree/lineage-24.0) sources. The LineageOS device documentation specifies Android 16 firmware. The camera donor is an Android 17 stock archive used only for file extraction. Preserve the device tree's firmware requirements.

## 2. Add the source

Run commands from the Android source root in Bash. Choose one method.

**Android repo manifest.** Save the [provided manifest](../config/motocamera.xml) as `.repo/local_manifests/motocamera.xml`. If you already have a local manifest with that name, merge the entries. Do not add a second project at the same path.

```xml
<manifest>
    <remote name="motocamera-github" fetch="https://github.com/" />
    <project name="amog-nhk/MotoCameraPort"
             path="vendor/motorola/motocamera"
             remote="motocamera-github"
             revision="refs/heads/main" />
</manifest>
```

```sh
repo sync vendor/motorola/motocamera
```

For repeatable builds, pin the project revision to a commit you have reviewed.

**Direct Git checkout.** For a local trial, use the following command if the destination is free.

```sh
git clone --branch main https://github.com/amog-nhk/MotoCameraPort.git vendor/motorola/motocamera
```

## 3. Prepare the six inputs

### Automatic TAR handling

If the ROM already inherits `motocamera.mk`, place one authorized archive beside it and run the normal product build. For example, from the Android source root with the TAR in that directory, run the following before `lunch`.

```sh
MC=vendor/motorola/motocamera
cp -n roadstr-camera-inputs-A171WRH.35-24.tar "$MC/"
```

A build host can provision the file at `vendor/motorola/motocamera/roadstr-camera-inputs-A171WRH.35-24.tar` as part of its existing private vendor input setup. The public clone contains no OEM binaries. The build runs offline and requires no separate TAR extraction command or pip packages for the generation step. Keep private files out of source commits, shared caches and public artifacts.

The [Soong rule](../Android.bp) accepts either one `roadstr-camera-inputs-*.tar` in the camera project root or a complete existing `proprietary/` extraction. The uncompressed TAR must contain exactly the six regular files in [proprietary-files.txt](../proprietary-files.txt), each prefixed with `proprietary/`. File sizes and SHA-256 digests must match the [stock manifest](../config/stock-files.json). The rule rejects duplicate or unknown entries, links, multiple archives, and conflicting loose files. It verifies the original APK with `aapt2` before exposing the six generated outputs to the installation modules. No command writes into the source tree during Make evaluation.

If Make reports a missing `com.motorola.camera5.roadstr.xml`, check the archive location first. The TAR belongs **inside the camera project**. If you have a partial extraction, a valid archive can supply missing entries. Inspect any conflicting files and move them aside. To diagnose the local inputs, run `python3 "$MC/scripts/extract.py" --check`. Local checks use temporary storage when reading a TAR.

### Initial integration and firmware ZIPs

For a new target, set `BASELINE` to the saved clean roadstr target-files ZIP or directory. Run the checks in the same shell. If you have only the original XT2601-4 RETIN `A171WRH.35-24` ZIP, set `FIRMWARE` to its absolute path. The firmware extractor pins the [archive digest](../config/firmware.json). It needs about 23 GiB of scratch space. Leave `FIRMWARE` unset when using a TAR or existing extraction.

```sh
MC=vendor/motorola/motocamera
: "${BASELINE:?Set BASELINE to the clean roadstr target-files ZIP or directory}"
command -v aapt2
python3 -m venv "$MC/.venv"
PY="$MC/.venv/bin/python"
"$PY" -m pip install -r "$MC/scripts/requirements.txt"
"$PY" "$MC/scripts/source.py"
if [ -n "${FIRMWARE:-}" ]; then
    "$PY" "$MC/scripts/extract.py" "$FIRMWARE"
fi
"$PY" "$MC/scripts/check.py"
"$PY" "$MC/scripts/audit.py"
```

Expect six build inputs and 44 packaged ARM64 libraries. For a full ZIP inspection, add `--references` to both extraction and checking for all 74 reviewed files. Use `--scratch` with an existing directory on a larger volume if needed. The patch generator, audit and staged checks also accept the TAR directly.

### Create a private archive from an existing extraction

To reuse your own verified extraction on another private build host, choose a new archive path outside the source tree. From the ROM root, run the following in Bash. Keep the archive out of Git, shared caches and CI artifacts.

```sh
MC=vendor/motorola/motocamera
(
  set -e
  umask 077
  cd "$MC"
  test -d proprietary/product
  python3 scripts/extract.py --check
  mapfile -t inputs < proprietary-files.txt
  output="$HOME/roadstr-camera-inputs-A171WRH.35-24.tar"
  set -C
  tar -cf - -- "${inputs[@]/#/proprietary/}" > "$output"
)
```

## 4. Choose the validation mode

Start with the strict comparison. The first command below is specific to LineageOS.

```sh
"$PY" "$MC/scripts/check_lineage.py"
"$PY" "$MC/scripts/check.py" --baseline "$BASELINE"
```

The reviewed LineageOS lists omit `vendor/lib64/libSNPE.so`. The Motorola donor library lacks all 44 C++ symbols requested by the wrapper. The strict check is expected to flag this. A source-list comparison cannot confirm what is installed in an image.

| Mode | Use and limits |
| --- | --- |
| Default | Requires the reviewed vendor identity, accessible provider and matching symbols. Investigate every error before proceeding. |
| `--core-only` | For limited offline evaluation. Reports SNPE issues and a differing nonempty vendor fingerprint while preserving the other hardware and ownership checks. Adds no runtime fallback. |
| `--private-snpe` | Separate experiment with an authorized, hash-pinned runtime. Follow the [SNPE preparation guide](snpe.md) first. Requires the provider and link in the built image. |

For example, run the limited comparison with the following command.

```sh
"$PY" "$MC/scripts/check.py" --baseline "$BASELINE" --core-only
```

Use the same scope for baseline and built checks. Stop on a duplicate app, a mismatched sensor or tuning file, a missing camera service or any other unresolved error. Do not change the HAL, expose private vendor libraries globally or relax SELinux to pass these checks.

## 5. Inherit the product

On LineageOS, generate and dry-run a patch against your actual checkout. For another AOSP ROM, set `PRODUCT_MK` to its roadstr product makefile. Supply any additional proprietary lists with repeated `--list` arguments.

```sh
PRODUCT_MK=device/motorola/roadstr/lineage_roadstr.mk
"$PY" "$MC/scripts/rom.py" "$PRODUCT_MK" --patch motocamera.patch
git -C "$(dirname "$PRODUCT_MK")" apply --check "$PWD/motocamera.patch"
```

Review `motocamera.patch`. The generator leaves the device tree unchanged. To use the reviewed patch, run the following command from the ROM root.

```sh
git -C "$(dirname "$PRODUCT_MK")" apply "$PWD/motocamera.patch"
```

Alternatively, add the inheritance line manually after the product sets `PRODUCT_DEVICE := roadstr`. Add it exactly once.

```make
$(call inherit-product, vendor/motorola/motocamera/motocamera.mk)
```

For the private SNPE experiment, generate the patch with `--private-snpe` instead. It includes both the base product and `snpe.mk`. Review the [base patch](lineage-24.0-roadstr.patch) and [optional patch](lineage-24.0-snpe.patch) as examples.

## 6. Build and inspect

Follow the ROM's normal full product build procedure. In LineageOS, initialize the environment and select the actual roadstr target using the branch's build instructions. The product name is `lineage_roadstr`. An app-only build cannot confirm inclusion in the final images.

After the build, set `TARGET_FILES` to the newly generated target-files ZIP. Run these checks from the Android source root, adding the same mode flag used for the baseline where applicable.

```sh
: "${ANDROID_PRODUCT_OUT:?Select and build the roadstr product}"
: "${TARGET_FILES:?Set TARGET_FILES to the integrated target-files ZIP}"
"$PY" "$MC/scripts/check.py" --built "$ANDROID_PRODUCT_OUT"
"$PY" "$MC/scripts/check.py" --built "$TARGET_FILES"
```

Verify the APK digest and certificate against the [stock report](analysis.md), the product grants and single-display configuration, and the system DEX and library registration. Inspect final signed images separately. Source CI runs without firmware and cannot certify a ROM build.

## 7. Roll back or report results

Revert just the product inheritance change, including the optional SNPE line if used. Remove the local manifest entry if the project is no longer needed. Rebuild the clean product and compare it to the original baseline.

For a [GitHub issue](https://github.com/amog-nhk/MotoCameraPort/issues), include the device variant, ROM revision, camera port commit, validation mode and a sanitized error excerpt. Keep APKs, vendor files, signing material, identifiers and complete device logs private.
