# LineageOS 24.0 roadstr SNPE investigation

**44 of 44 imports matched in a separate ARM64 binary.** The optional source integration is ready for a build experiment. The original Motorola vendor library still satisfies zero of those imports. No actual LineageOS image or device has loaded this candidate in our tests.

## Evidence

I checked the official GitHub branches at the following revisions.

| Source | Finding |
| --- | --- |
| [roadstr](https://github.com/LineageOS/android_device_motorola_roadstr/tree/0f699850e8a2d30c717881f5e7f9a7aa0a3f61e1) | The product inherits the shared device tree. Neither its proprietary list nor its extraction rules supply the required runtime. |
| [sm8750-common](https://github.com/LineageOS/android_device_motorola_sm8750-common/blob/da3c852ddfe261ccfef3e67f5f03594d18a36a21/proprietary-files.txt) | Includes HTP V73 skeleton, preparation and stub files. These cannot satisfy the wrapper's direct dependency on the ARM64 `libSNPE.so`. |
| [Motorola hardware](https://github.com/LineageOS/android_hardware_motorola/tree/b78fce4c5dde768e3f8a0b445465138d6778d5f4) | No SNPE implementation found. |
| [Historical Android ARM64 reference in openpilot](https://github.com/commaai/openpilot/blob/85ff2fe9cbd3735b7be922c3e9559f7f71b8d880/third_party/snpe/aarch64-android-clang6.0/libSNPE.so) | The Git LFS SHA-256 matched the downloaded bytes. This third-party Qualcomm runtime is separate from LineageOS. Its provenance and license require review before use. |

The RETIN vendor library exposes 498 names beginning with `Snpe_`. The APK expects the older C++ interface in namespace `zdl`. The scan also examined 713 APK, ZIP, JAR and APEX-family archives in four donor partitions for SNPE filenames and ARM64 library candidates. It found no matching provider. This search did not mount nested APEX payloads or execute binaries.

The [machine-readable result](../config/snpe-abi.json) lists each matched name and ELF type, including 41 functions and three objects. The candidate's load segments have 65536-byte alignment. The 291 strong undefined symbols in that candidate have matching names in the following sources.

| Source | Matches |
| --- | ---: |
| APK's unchanged `libc++_shared.so` | 131 |
| [LineageOS libc](https://github.com/LineageOS/android_bionic/blob/ff3bb041547924ac1a7504e4b3bd3ea18169ca2f/libc/libc.map.txt) | 143 |
| [libm](https://github.com/LineageOS/android_bionic/blob/ff3bb041547924ac1a7504e4b3bd3ea18169ca2f/libm/libm.map.txt) | 11 |
| [libdl](https://github.com/LineageOS/android_bionic/blob/ff3bb041547924ac1a7504e4b3bd3ea18169ca2f/libdl/libdl.map.txt) | 5 |
| [liblog](https://github.com/LineageOS/android_system_logging/blob/336e1707c8258adf1f1c5c5511218b533f3a22e8/liblog/liblog.map.txt) | 1 |

The check includes explicit ELF version requirements. One weak import, `_Offload_get_device_number`, remains unassigned. Source export maps cannot prove the exports in a particular built image. Matching signatures cannot establish C++ object layout, DLC model compatibility, hardware acceleration, loader namespace access or which camera features use SNPE.

## Optional integration for developers

The default port keeps the vendor check. The experiment installs a hash-pinned provider at `/product/lib64/motocamera/libSNPE.so` with a link under `/product/priv-app/MotCamera5/lib/arm64/`. [PackageAbiHelperImpl](https://github.com/LineageOS/android_frameworks_base/blob/1688fd18778de2d521a1727e753e049745d70df4/services/core/java/com/android/server/pm/PackageAbiHelperImpl.java#L206) derives that directory for clustered installs. [LoadedApk](https://github.com/LineageOS/android_frameworks_base/blob/1688fd18778de2d521a1727e753e049745d70df4/core/java/android/app/LoadedApk.java#L708) adds it to library search paths. The [Soong template](../config/private-snpe.bp.in) requests ELF validation and includes a build-time digest check. It changes neither the public libraries list nor the APK. Runtime access through the link needs testing, especially after application updates.

Start with the [base extraction instructions](integration.md). Use an authorized, independently reviewed copy of the exact runtime. The source ZIP omits this binary. The historical reference provides no assurance of security support. Do not ship it in a privileged app based on this comparison alone.

The optional provider works with either the camera TAR or an existing extraction. Set `SNPE` to an authorized local copy of the pinned provider. With the Python environment from the integration guide, the shorter preparation path is available for these exact audited bytes.

```sh
MC=vendor/motorola/motocamera
"$PY" "$MC/scripts/snpe.py" "$SNPE" --prepare
"$PY" "$MC/scripts/check.py" --private-snpe
```

The shorter path verifies the provider and APK components, ELF dependencies, alignment and all 44 symbol names and types against the pinned report. It relies on the prior 291-import analysis. To repeat that analysis, use the full procedure below. Both paths require explicit `snpe.mk` inheritance to include the provider. Neither changes the vendor library or confirms runtime loading.

Use the `PY` interpreter from the integration guide. Set `SNPE` to the reviewed local file and `MAPS` to a directory containing the four linked map files at their pinned revisions. From the ROM root, reproduce the audit with Python 3.11 or later and the project dependencies.

```sh
MC=vendor/motorola/motocamera
"$PY" "$MC/scripts/native.py" "$SNPE"
"$PY" "$MC/scripts/snpe.py" "$SNPE" --maps "$MAPS"
"$PY" "$MC/scripts/check_lineage.py" --private-snpe
```

For a local development build, the following preparation creates three ignored files under `proprietary/snpe/`. They are the approved runtime, a build-only copy of the APK's C++ library and Android.bp. [LineageOS Soong](https://github.com/LineageOS/android_build_soong/blob/e25cd8c9937ec7a739a209a310986064d4785dce/cc/cc.go#L1606) excludes product variants from its normal SDK selection. The template declares the exact C++ dependency explicitly and marks it non-installable. Preparation alone does not select the modules. Run it before Soong discovers Android.bp files.

```sh
"$PY" "$MC/scripts/snpe.py" "$SNPE" --maps "$MAPS" --prepare
"$PY" "$MC/scripts/check.py" --baseline "$BASELINE" --private-snpe
git -C device/motorola/roadstr apply --check "$PWD/$MC/docs/lineage-24.0-snpe.patch"
```

Review the [two-line patch](lineage-24.0-snpe.patch) as an alternative to the one-line integration. It inherits the base port and then `snpe.mk`. If the base port is already present, add only the second line. Keep all vendor identity, sensor and tuning checks. The LineageOS Android 16 firmware prerequisite may cause separate mismatches with the Android 17 donor. Investigate any such failures before building.

After building, run `"$PY" "$MC/scripts/check.py" --built "$TARGET_FILES" --private-snpe` on the integrated target-files ZIP or Linux staging directory. This mode verifies the exact provider, app link and stock inputs. It rejects a competing public vendor SNPE declaration and cannot be combined with `--core-only`. To revert the experiment, remove the `snpe.mk` inheritance and rebuild cleanly.

## Tests performed

The source patch passed a dry run on the pinned official checkout. The offline tests verified module selection, preparation, static matching, baseline handling and a synthetic target-files ZIP. Negative tests covered changed bytes, incorrect links, missing inputs and conflicting destinations. The build graph, real target files, linker behavior and camera operation remain unverified. No phone or maintained ROM tree was modified.
