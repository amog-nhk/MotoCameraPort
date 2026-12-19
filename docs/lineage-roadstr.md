# LineageOS 24.0 compatibility review for XT2601-4

**Optional SNPE experiment.** The [follow-up investigation](snpe.md) covers the separate ARM64 provider, the two-line patch and use of `--private-snpe`. It matched all 44 symbols in an offline comparison. The instructions below describe the original vendor-only check.

**The official target matches the India model. Moto Camera compatibility remains unverified.** The [LineageOS device page](https://lineageos.github.io/lineage_wiki/devices/roadstr/variant3/) identifies variant 3 as the Motorola edge 70 (India), model XT2601-4, codename roadstr. Its [device record](https://github.com/LineageOS/lineage_wiki/blob/434523ca96dca0db03f5da0acd80943a69046be0/_data/devices/roadstr_variant3.yml) specifies LineageOS 24.0 and an Android 16 firmware prerequisite. Android 17 is the LineageOS platform version and the version of the Motorola camera donor.

## What the sources establish

| Check | Finding | Consequence |
| --- | --- | --- |
| Product | The [product makefile](https://github.com/LineageOS/android_device_motorola_roadstr/blob/0f699850e8a2d30c717881f5e7f9a7aa0a3f61e1/lineage_roadstr.mk) defines `lineage_roadstr` and an Android 16 W1WRS36.39-115-4 build identity. The [device tree](https://github.com/LineageOS/android_device_motorola_roadstr/blob/0f699850e8a2d30c717881f5e7f9a7aa0a3f61e1/device.mk) inherits `sm8750-common` and the roadstr vendor makefile. | Use the two official trees together. The product identity override alone cannot establish the value of the staged vendor fingerprint. |
| Firmware | Both proprietary list headers identify W1WRS36.39-115-2 as their default source. Our APK and comparison hashes come from A171WRH.35-24. | Keep firmware, system SDK, vendor SDK and app target SDK separate. Preserve the ROM's hardware stack. Do not import the donor's firmware or relax the vendor hash checks. |
| Camera stack | The [device list](https://github.com/LineageOS/android_device_motorola_roadstr/blob/0f699850e8a2d30c717881f5e7f9a7aa0a3f61e1/proprietary-files.txt) declares the Qualcomm service, init and VINTF files, all three matching sensor module names and all three tuning names. Its [extraction rules](https://github.com/LineageOS/android_device_motorola_roadstr/blob/0f699850e8a2d30c717881f5e7f9a7aa0a3f61e1/extract-files.py) adapt several camera dependencies. | Matching paths give no guarantee of matching bytes, ABI or runtime behavior. Leave the ROM's extraction rules intact. |
| Direct vendor dependencies | The device list declares `libarcsoft_qnnhtp.so`. The [common list](https://github.com/LineageOS/android_device_motorola_sm8750-common/blob/da3c852ddfe261ccfef3e67f5f03594d18a36a21/proprietary-files.txt) declares `libcdsprpc.so`. Neither list declares `vendor/lib64/libSNPE.so`. | Check the staged vendor tree and app linker namespace. SNPE stub and DSP files cannot establish that the library required by `libqc-snpe.so` is available. This may affect a feature path. There is no evidence yet of a launch failure. |
| App ownership | None of the six port destinations occurs in those two official lists. [LineageOS mobile defaults](https://github.com/LineageOS/android_vendor_lineage/blob/be774b63454706df377dffaeaa2f55a06a4ecb72/config/common_mobile_full.mk#L18-L21) select Aperture unless disabled. | Keep Aperture as a fallback. Check the full generated product for duplicate package names, XML registration, and existing Soong modules before enabling Moto Camera. |

The [pinned comparison](../config/lineage-roadstr.json) records four source revisions, hashes of six inspected inputs, and all 12 provider, sensor, tuning and direct vendor-library paths. Eleven are declared. The remaining path is `libSNPE.so`. Source lists cannot rule out other providers of that file.

## Developer checks

Run from the root of the matching Android checkout after placing the port at the documented path. These commands only inspect files.

```sh
MC=vendor/motorola/motocamera
python3 "$MC/scripts/check_lineage.py"
python3 "$MC/scripts/check.py" --baseline "$BASELINE"
git -C device/motorola/roadstr apply --check "$PWD/$MC/docs/lineage-24.0-roadstr.patch"
```

The first command compares declared destinations, including source-to-destination remaps, against the pinned review. It intentionally exits 1 for an unresolved path, a changed input or an ownership collision. On the reviewed sources it reports SNPE. The second command needs a clean staged product or target-files ZIP and SDK aapt2. It checks the vendor fingerprint, provider declaration, camera files, public lists, SNPE symbols and package ownership. The supplied donor fails full SNPE qualification. See [the scope of core-only checks](compatibility.md) before evaluating a candidate. The third command tests whether the [optional one-line patch](lineage-24.0-roadstr.patch) fits. It passed on the pinned official product file. No patch was applied.

Only after review, use the patch **or** the inheritance line in the [developer guide](integration.md) once. Keep existing permissions and camera provider policy intact. Inspect the built APK, DEX registration, linker visibility and auxiliary-camera access, then use an approved test environment for preview, lens switching, HDR, portrait, night, Motion Photo and video. No target build or device test was performed for this comparison.

## Why the older community tree differs

The [community LineageOS 23.2 product](https://github.com/soytony/android_device_motorola_roadstr/blob/8ba168764b1ee3670291b58418b372956f946a3d/lineage_roadstr.mk) targets a different baseline. Its [blob list](https://github.com/soytony/android_device_motorola_roadstr/blob/8ba168764b1ee3670291b58418b372956f946a3d/proprietary-files.txt) already covers all six destinations including MotCamera5 and the required signature library. The duplicate check detected all six. Do not stack the port on that configuration. Its auxiliary-camera properties and Motion Photo workaround are leads for targeted tests only.
