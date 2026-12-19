# Roadstr firmware findings

**Result** — A reproducible extraction and a first build definition are available. The remaining question is whether a particular ROM can load the camera and its processing libraries through its existing vendor implementation.

## Device and firmware

| Evidence | Result |
| --- | --- |
| Archive identity | XT2601-4 and RETIN from the filename. Internal metadata identifies Motorola Edge 70, roadstr, Android 17. |
| Firmware | `motorola/roadstr_g/roadstr:17/A171WRH.35-24/322536-0accc:user/release-keys` |
| System and vendor | System SDK 37, vendor SDK 35. Both report the 2026-10-01 security patch. Keep these SDK levels distinct. |
| Vendor fingerprint | `motorola/roadstr_g/roadstr:15/VWR35HV-A171-ST3/322536:user/release-keys` |
| Archive SHA-256 | `7a4a74cc412383d59992318538d7ef0c7f6da7e49ee361b11a2eb90b11c86556` |
| Checks | All 24 sparse super chunks matched their XML MD5 values and ZIP CRCs. LP header and table SHA-256 checks passed. Seven nonempty logical partitions were indexed. |
| Provenance limit | These are consistency checks on a user-provided archive. No independent OEM firmware authentication or live-device comparison was performed. |

## Camera package inventory

The only APK in the stock MotCamera5 package directory was `/product/priv-app/MotCamera5/MotCamera5.apk`, 208,115,788 bytes. No split APKs were present there. Do not transfer source-build ODEX or VDEX files.

| Field | Value |
| --- | --- |
| Application | `com.motorola.camera5` version 10.0.44.46, code 10004446 |
| Activities | `com.motorola.camera.Camera` and `com.motorola.camera.MirrorCameraActivity` |
| Android manifest | Minimum SDK 35, target SDK 35, arm64-v8a, extractNativeLibs enabled |
| APK SHA-256 | `7d549186010bbebdb2e50ce51bca9ca80986d28d259e9e0f6df36ef9068dee25` |
| Signer | APK Signature Scheme v3 verified with Android SDK apksigner. Signer certificate SHA-256 is `be8804a55e9045a580d204979f6efb15c058731aa1021b78c046feab8ae76a26`. |
| Integrity | All 3,607 APK members passed CRC checks. SDK 34 zipalign passed with 4 KiB native alignment. A separate offset and ELF program-header check found all 44 JNI entries aligned to 16 KiB with compatible PT_LOAD alignments. Runtime compatibility remains unverified. |

## Dependency report

**Java.** The APK requires `com.motorola.motosignature`. Its DEX JAR and library registration XML were extracted from `system`. The separate MotoSignatureApp APK defines permissions and is not the required JAR. The two camera DEX files define 10,696 types. They have 1,314 external class descriptors. A type-table comparison found no unresolved direct Motorola class descriptors. This cannot detect reflection, hidden APIs, missing methods or service contracts.

The optional `moto-settings` and `moto-core_services` JARs overlap 6 and 127 APK-defined classes respectively. They stay outside the default build. The optional AndroidX window extensions and sidecar have 10 and 16 external type matches respectively. Check the target framework's implementations and class loader context.

**Native.** All 44 embedded libraries are 64-bit AArch64. Their direct ELF dependencies include 16 distinct names outside the APK. Thirteen appear in the stock system public list. The remaining three have stock vendor copies.

| APK consumer | Vendor dependency | Stock evidence and next check |
| --- | --- | --- |
| `libqc-snpe.so` | `libSNPE.so` | The supplied vendor library exports none of the wrapper's 44 required Qualcomm zdl C++ symbols. It is also absent from the inspected public lists. Check which processing path the device actually selects. |
| `libarcsoft_singlecam_bokeh_7750.so` | `libarcsoft_qnnhtp.so` | Listed in vendor/etc/public.libraries.txt. Verify symbol compatibility and bokeh processing. |
| Same bokeh library and `libarcsoft_tfs_grf_7750.so` | `libcdsprpc.so` | Public on stock. Check DSP access and transitive dependencies on the target. |

All three are optional in the app manifest. A feature that loads one of the named JNI consumers can still fail if its ELF dependency is inaccessible. Of 99 optional native declarations, 60 had no same-name embedded library or regular file in the inspected 64-bit library paths. This search excludes nested APEX contents and symlink resolution. It does not establish 60 missing runtime requirements. See [the graph](../config/dependencies.json) for direct edges, matching paths, vendor dependencies and manifest flags.

**Permissions.** All three privileged grants in stock product XML are requested by the APK. Review `STOP_APP_SWITCHES`, `WRITE_SECURE_SETTINGS` and `START_ACTIVITIES_FROM_BACKGROUND` against the target platform. MotoSignatureApp defines eight requested Motorola permissions. MotColorTone defines two more. The companion APK signatures matched the camera certificate. Neither companion is installed by this draft. Check permission owners and denied calls before considering additional components. No hidden-API exemption, managed-device configuration, Lens property or permissive policy is enabled.

**Provider and sensors.** The vendor VINTF fragment specifies AIDL camera provider v2, `ICameraProvider/vendor_qti/0`. The stock init file names `vendor.qti.camera.provider-service_64`. The APK's roadstr configuration describes three physical cameras and four roles. Rear main maps to `mot_s5kgnj`, front to `mot_s5kjns`, and wide and macro share `mot_s5kjns_uw`. The vendor image contains matching sensor and tuning filenames. No camera ID or capability was measured on a phone. The stock system_ext properties also list the package for auxiliary-camera access. Compare the target's effective properties without overwriting its existing allowlist.

## Single-display adaptation

The donor manifest exports two enabled aliases for overlapping Motorola capture actions. `LaunchAction` targets the main camera. `LaunchActionCli` targets a cover-screen activity. A [product sysconfig rule](../config/roadstr-camera-components.xml) disables the latter only. The package, normal capture entry points and secure handlers remain intact. Verify dispatch on the target ROM.

## Extraction scope and next phase

The full local selection has 74 files. Six supply the first build and 68 are retained for comparison, including optional framework pairs, companion packages, vendor libraries, camera tuning, public-library lists and provider metadata. The separate APK inspection directory contains unpacked JNI, DEX, the manifest and nine roadstr assets. [The file manifest](../config/stock-files.json) records the original path, logical partition, inode, Unix mode, size, SHA-256, local role and redistribution status.

A clean extraction from the supplied ZIP reproduced all 74 hashes. The local verifier checked all six build inputs, the reviewed Soong paths and every JNI hash. Negative checks rejected the wrong archive and an incomplete product root. A complete ROM build, namespace and SELinux checks, 16 KiB testing, camera launch, capture, image quality and stability remain pending.

For integration, use the [developer guide](integration.md) and the actual ROM revision, product tree and staged baseline. Check module collisions, framework APIs, library visibility and privilege grants. The example patches were tested with dry runs only.
