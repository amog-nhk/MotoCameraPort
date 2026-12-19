# MotoCameraPort

Use [the source-only checks](CONTRIBUTING.md) before publishing. Keep the explicit public file list, LF line endings and checksums in sync. Never push or upload proprietary inputs.

Read [the SNPE investigation](docs/snpe.md) for the optional private provider. Keep it opt-in and keep third-party binaries out of source archives. Verify installation paths and the digest. Symbol matching alone cannot establish runtime compatibility.

Read [the master instructions](MASTER_INSTRUCTIONS.md), [stock findings](docs/analysis.md) and [developer guide](README.md) before changing this port.

Work from local firmware. Consult public ROM sources when requested. Do not touch a phone, flash, install, change vendor components or publish proprietary files. Keep `proprietary/` and `reference/` private. Ask for the real target checkout before editing a ROM. The present draft is unbuilt and untested on hardware.

Verify with `python3 scripts/check.py` and `python3 scripts/audit.py`. Use `python3 scripts/check.py --references` for a full local extraction. Review the source-only archive contents before sharing.

Run `python3 -m unittest discover -s tests -v` before packaging. The donor SNPE library lacks the expected C++ exports. Never report a core-only evaluation as full native compatibility. Keep [the comparison matrix](docs/compatibility.md) current for each tested branch.

For LineageOS, start with [the XT2601-4 source review](docs/lineage-roadstr.md). Compare both roadstr and sm8750-common using `scripts/check_lineage.py`. Keep the Android 16 firmware requirement distinct from the Android 17 app donor. Do not apply the example patch to another tree without review.
