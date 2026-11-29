# OpenMinis unsigned iOS build

This temporary repository contains a manually triggered GitHub Actions workflow for building the public OpenMinis source at commit `1a71df0f381cefde80bf912b723de6f9831bc177` on a standard GitHub-hosted macOS runner.

- The workflow checks out the pinned upstream commit and recursive submodules.
- It builds the native dependencies, resolves Swift packages, and archives the `Minis` scheme with code signing disabled.
- A successful build publishes an unsigned IPA, its SHA-256, and build provenance as a public prerelease asset.
- No personal signing certificate, provisioning profile, device identifier, provider credential, or user configuration is included.

The IPA is not directly installable until it is signed with an appropriate certificate and provisioning profile. The upstream project is [OpenMinis/OpenMinis](https://github.com/OpenMinis/OpenMinis), licensed under GPL-3.0.
