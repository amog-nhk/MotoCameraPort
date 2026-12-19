# Contributing to MotoCameraPort

Use a standalone source checkout for development. Keep firmware, extracted inputs, APKs, ELF files, signing material and private reports out of Git, CI logs and issues. Review the [compatibility evidence](docs/compatibility.md) and [integration guide](README.md) before changing device behavior.

## Local checks

Run these commands at the repository root with Python 3.11 or newer, Git and GNU Make. The tests need no Android checkout, network, firmware or device.

```sh
python3 -B scripts/source.py
python3 -B -m unittest discover -s tests -v
python3 -B scripts/source.py --index
```

The index check compares every staged path, mode and byte with the reviewed source inventory. It requires a standalone Git repository. Use the first two commands for a source ZIP. The workflow runs the same source checks on pushes and pull requests. It cannot verify firmware, build an Android image or certify camera operation.

## Updating the source snapshot

1. Inspect the complete diff. Add any new public source files explicitly to `FILES` in `scripts/source.py`. Keep UTF-8 text with LF endings. Review the generated files for private data.
2. Run `python3 -B scripts/source.py --refresh` to regenerate `SHA256SUMS`. Stage only the reviewed source files and the new manifest. Review `git diff --cached --check` and `git diff --cached`.
3. Repeat the local checks above. To create a new archive, run `python3 -B scripts/source.py --index --zip ../MotoCameraPort-source.zip` with an unused output name. The script refuses to overwrite a file. It exports only the explicit list and verifies every byte.
4. For changes affecting the payload, rerun extraction, the APK and ELF audits, the [LineageOS comparison](docs/lineage-roadstr.md) and both ROM staging checks on the intended build. Keep actual device results separate from source and fixture tests.

Report the model, ROM branch, relevant commit, source or staged check, expected result and a sanitized error excerpt. Remove account data, device identifiers, local paths and credentials.

## Publication status

This repository is an experimental source snapshot. No project-wide license has been selected. Review source licensing, third-party notices and redistribution rights before public release. No permission to redistribute OEM or Qualcomm binaries is supplied here. The SNPE experiment requires an authorized, independently reviewed runtime. Do not publish a populated development folder or upload device data.
