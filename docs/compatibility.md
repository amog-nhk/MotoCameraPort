# Compatibility report for Moto Camera 5 on roadstr

**Experimental, offline testing only.** The target is the single-display Motorola Edge 70 XT2601-4, RETIN, ARM64, Android 17 (SDK 37), vendor SDK 35. The source is Motorola build `A171WRH.35-24`. No ROM has been compiled or run with this port. Other models and platform versions remain outside the tested scope.

## Platform checks

### Automatic build inputs

GNU Make selected the camera with only the private TAR present. Running the generation tool directly with the declared globs, Android SDK `aapt2` and the real TAR reproduced all six pinned hashes. Loose inputs reproduced the same six hashes. The Blueprint formatter accepted the module definitions. The 25 source tests cover the two input modes, conflicting or missing files, generated output references and manifest rejection.

With the TAR present, the baseline and integrated staging fixtures passed their expected positive and negative cases. Both LineageOS patch variants passed dry runs. The separate SNPE provider passed pinned preparation and the full 44-symbol and 291-import comparison. These are host and fixture tests. Full Soong execution, a real integrated image and on-device processing remain unverified.

### Input recovery checks on 25 December 2026

A clean checkout reproduced the missing roadstr feature XML error. Restoring the private TAR verified all six files and GNU Make selected MotCamera5. The full RETIN ZIP reproduced all 74 stock hashes. The APK certificate, 44 JNI libraries, alignment checks and the four platform checks below passed again. Both generated LineageOS patches passed a dry run on the pinned checkout.

The 20 source tests cover missing files, partial restores, wrong hashes, unsafe TAR entries, patch generation and conflicting feature declarations. The 12 local payload and staging cases and 10 optional SNPE cases passed with test fixtures. The default LineageOS comparison still reports a missing vendor SNPE declaration. No integrated Android build or phone was available for this test.

### Reverification on 19 December 2026

| Local check | Result |
| --- | --- |
| Fresh extraction from the pinned RETIN ZIP | 74 of 74 stock hashes reproduced. APK v3 signer, zipalign, archive integrity and the six Soong inputs passed. |
| JNI and DEX audit | All 44 packaged libraries matched their recorded dependencies and SHA-256 digests. ZIP data offsets and ELF load segments met the 16 KiB alignment checks. The DEX counts matched the [stock analysis](analysis.md). |
| LineageOS GitHub branches | The current roadstr, sm8750-common and Motorola hardware heads matched the [pinned investigation](snpe.md). The vendor-only comparison flagged the absent SNPE declaration as expected. The optional comparison had no remaining source-list conflicts. |
| SNPE | The stock library still lacks 44 symbols. The separate candidate reproduced the [static comparison](../config/snpe-abi.json) including 291 strong imports and one weak import. |
| Test coverage | 15 public source tests, 12 local stock and staging cases, and 10 local SNPE preparation and staging checks passed. These include deliberate failures with invalid inputs. The local fixtures require private files and are excluded from the public archive. |

The four presigned checks were repeated in a UTF-8 environment with Git's `touch` available for the upstream success stamp. The GitHub workflow covers only the public source tests. Real target files, a Linux build, device testing and redistribution review remain outstanding.

### APK checks by platform

The original `com.motorola.camera5` 10.0.44.46 APK retains its v3 signature and 44 embedded ARM64 libraries. Its minimum and target SDK are both 35. The following checks used the same APK with SDK Build Tools 34.0.0 on Windows.

| Build source | Presigned prebuilt check | Manifest library checks | Device evidence |
| --- | --- | --- | --- |
| [AOSP 17 r2](https://android.googlesource.com/platform/build/soong/+/refs/tags/android-17.0.0_r2/scripts/check_prebuilt_presigned_apk.py) | Passed | Passed | Platform scripts only |
| [LineageOS 24.0](https://github.com/LineageOS/android_build_soong/tree/e25cd8c9937ec7a739a209a310986064d4785dce) | Passed | Passed | [India variant and official device sources](lineage-roadstr.md). The integration patch passed `git apply --check`. |
| [crDroid 17.0](https://github.com/crdroidandroid/android_build_soong/tree/a30ba97c8a46501e96e88e2943854507cf17de51) | Passed | Passed | No roadstr product verified |
| [Evolution X cnb](https://github.com/Evolution-X/build_soong/tree/a4dae383dc2e03536f7185306124961d6feaf173) | Passed | Passed | A [community XT2601-2 tree](https://github.com/soytony/android_device_motorola_roadstr/blob/bffdfb22fbe302f9438de102c2df2bca85068d92/proprietary-files.txt) already owns all six inputs. The generator refused duplicate integration. |

The presigned checks used `--preprocessed --privileged --uncompress-priv-app-dex`. AOSP also checked the package name. The AOSP manifest command initially failed on Windows line endings. After normalizing the actual aapt2 output to LF, each upstream `enforce_uses_libraries` function accepted all four optional libraries, AndroidX alone and no optional libraries. Each rejected an omitted required library and reversed optional library order. These tests exercise packaging rules. They cannot establish that preview, capture, video or processing work.

## Native dependency blocking full qualification

The [LineageOS 24.0 follow-up](snpe.md) found an optional app-specific provider matching all 44 symbol names and types. Its 291 strong imports also match the reviewed source maps and APK. The default mode below still checks vendor SNPE. The opt-in mode separately checks the prepared provider and app link. Neither mode has been run on a real integrated ROM.

LineageOS specifies Android 16 firmware for its Android 17 product. Its device and common lists declare 11 of 12 reviewed vendor paths. The missing declaration is `libSNPE.so`. Check the actual staged files to confirm availability.

The camera wrapper `libqc-snpe.so` imports 44 Qualcomm `zdl` symbols. **The supplied vendor `libSNPE.so` exports none of those 44** and is absent from the inspected vendor public library list. Two JNI libraries contain the wrapper filename. Static strings cannot establish when the app loads it or which features require it.

Run `python3 scripts/native.py` after extracting references, or pass a candidate library path. Exit code 1 is expected for this donor. Keep private libraries private and preserve the ROM's provider, HAL and tuning.

Follow the [integration workflow](integration.md) with a clean roadstr target-files ZIP or staged directory. Full baseline and post-build checks reject a missing or incompatible SNPE library. For offline investigation, `--core-only` reports that limitation and a differing nonempty vendor fingerprint as warnings. It still checks device identity, SDKs, ARM64, AIDL provider v2, service, six sensor and tuning hashes, two directly linked vendor libraries and package ownership. The built check also verifies installed inputs and the display rule. This option changes no binaries and supplies no runtime fallback.

## Integration safeguards

- Only six of the 74 verified stock files enter the build. The other 68 support analysis. The existing camera app remains installed.
- AOSP treats [dex_import as install-only](https://android.googlesource.com/platform/build/soong/+/refs/tags/android-17.0.0_r2/java/java.go#4094). The JAR and registration XML are explicit install dependencies. Only MotCamera5 disables dex preoptimization and Soong's standard uses-library enforcement. Its required build rule verifies all six digests, package, SDKs, mandatory `com.motorola.motosignature` and ordered optional libraries before emitting the original grants.
- The [product rule](../config/roadstr-camera-components.xml) disables only the redundant cover-display alias `LaunchActionCli`. See the [device precedent](https://github.com/soytony/android_device_motorola_roadstr/blob/bffdfb22fbe302f9438de102c2df2bca85068d92/configs/sysconfig/motcamera-component-overrides.xml) and [framework parser](https://github.com/LineageOS/android_frameworks_base/blob/1688fd18778de2d521a1727e753e049745d70df4/services/core/java/com/android/server/SystemConfig.java#L1018).
- Blueprint parsing, isolated GNU Make tests and staged directory and ZIP fixtures cover source selection and failure handling. Fixtures were assembled from donor files. A complete Linux product build and hardware testing remain outstanding.
