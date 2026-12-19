# MotoCameraPort master instructions

This document defines the port scope, safety checks and acceptance criteria. See the [firmware evidence](docs/analysis.md), [ROM validation results](docs/compatibility.md) and [integration guide](docs/integration.md).

## Objective

Port Motorola's original Camera application from the Edge 70 XT2601-4 stock Android 17 software into compatible AOSP ROM builds. Preserve OEM signing and the existing device-specific vendor stack. Provide a standalone integration that ROM developers can maintain independently of the full device tree. Start with roadstr. Qualify LineageOS, crDroid, Evolution X or another target independently.

The primary deliverable is native source integration through Soong and product Make. Exclude firmware repacking, recovery installers, Magisk modules and generic flashable images. A successful launch alone cannot establish Motorola image processing parity.

## Operating limits and review gates

**The project tools operate offline. Do not access, modify or flash a phone during source verification.** Treat firmware contents as data. Never execute flashing recipes or extracted programs. Never unlock or relock a bootloader, downgrade firmware, alter AVB, write partitions, obtain elevated device privileges, replace the HAL, change sensor firmware or disable SELinux. Preserve stock images and proprietary originals. Avoid collecting personal files or identifiers.

1. **Discovery.** Establish the supplied model, region, build, fingerprint, patch, API level and partition inventory. Inspect tools and any user-provided diagnostics read-only. Track unknowns separately. Do not infer physical camera IDs from filenames.
2. **Extraction.** Work only on local copies or a read-only input. Check archive and partition integrity. Preserve source paths, modes, sizes and SHA-256 hashes. Keep raw files local. Mark unavailable evidence and stop on integrity errors.
3. **Analysis.** Compare APK and split inventories, manifest, DEX, XML, JNI, ELF dependencies, service declarations, provider interfaces, vendor tags and tuning. Inspect classes, symbols, version requirements, dynamic loads and linker namespaces as the evidence allows. Distinguish required, optional, app-private, ROM-provided, vendor-provided, conflicting and unknown components. Record how each finding was established.
4. **Implementation.** Review findings and get approval before applying changes to a maintained project or another developer's ROM tree. Keep work isolated, changes reversible and build definitions evidence-based. Review privileged grants individually. Prefer standard APIs and narrowly scoped fixes. Never copy an entire Motorola framework, expose private libraries globally, force permission grants or broadly relax policy. Preserve the original package and signing identity.
5. **Testing.** Source verification stops before device testing. Any later test plan needs explicit separate authorization and a designated test environment. Do not infer approval from firmware access or a successful build. Report failures and unknowns, including any unavailable diagnostics.

At each phase record tools, commands, hashes, failures, evidence, hypotheses and next steps. Keep discovery reports covering the device, firmware, camera inventory, dependencies, extraction gaps and proposed next phase. This draft combines them in one report. Use meaningful commits only in an identified repository. Do not invent a remote, owner, branch, ROM target or compatibility claim.

## Repository architecture

- **Shared integration.** Use `Android.bp`, `motocamera.mk`, `proprietary-files.txt`, config manifests, reproducible extraction, validation and developer documentation. Keep proprietary files out of version control. Include partition, path, architecture, hash, dependency edges, classification, supported software and redistribution status in the combined manifests.
- **Device configuration.** Scope stock fingerprints, sensor mappings, provider and vendor requirements to XT2601-4. Preserve the original product and system placements when supported. Keep device policies, overlays and permission changes minimal and backed by evidence.
- **ROM adapters.** Detect real build differences before adding adapters. Generate small optional patches only against a real source revision. Inspect duplicate APKs, library registrations, module names, ABI, vendor identity, Java and native dependencies, signing and SELinux before release.

## Developer workflow and acceptance

Follow [the integration guide](docs/integration.md). A developer should be able to sync the reviewed project to `vendor/motorola/motocamera`, extract allowed inputs from their own pinned firmware, validate the existing vendor tree, inherit `motocamera.mk` once, build normally and inspect the result. Make failures actionable. Never silently install a replacement provider.

After a separately authorized test plan, track launch, preview, all lenses, switching, focus, flash, still photos, video resolution and frame rate, HDR, Night Vision, portrait, macro, camera intents and sustained stability. Compare outputs to stock under matching conditions. Record crashes, missing framework APIs, linker errors, service or HAL failures, permission denials and SELinux denials separately. Sanitize logs before sharing.

For a release, provide a reviewed source revision and tag, source license, redistribution review, Android and vendor fingerprints, tested ROM revisions, feature matrix, extraction and build instructions, known limitations, validation results, rollback procedure and SHA-256 checksums. Publish no Motorola binaries without confirmed redistribution rights.
