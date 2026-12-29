---
id: SAMS-15
title: Provide a reviewed offline WebSocket client for local Codex
status: Done
assignee: []
created_date: '2026-12-28T23:51:54Z'
updated_date: '2026-12-29T00:23:27Z'
field_updated_at:
  content: '2026-12-29T00:23:27.609Z'
  status: '2026-12-29T00:23:27.609Z'
labels: []
dependencies: []
priority: high
type: feature
ordinal: 5000
workflow_history:
  - at: '2026-12-28T23:51:54Z'
    status: In Progress
  - at: '2026-12-29T00:23:27Z'
    checked: {ac: [1, 2, 3]}
  - at: '2026-12-29T00:23:27Z'
    from: In Progress
    status: Done
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M28. A clean user needs active local Codex delivery without a global install, manual dependency choice, per-conversation environment or setup network request. Reviewers need verifiable provenance and an accurate explanation of the client.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Ship a portable client with the plugin only. Keep the core usable with the standard library and no change to global Python or other agent workflows.
- [x] #2 Check exact content before import and verify package provenance, license, source behavior, advisory coverage and failure paths. Document the boundary in the plugin and public guides.
- [x] #3 Exercise clean offline setup, plugin reuse, per-user isolation, tampering, explicit opt-out, compatible upgrades and active plus idle delivery with disposable Codex profiles.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M28. Verified the unchanged pure-Python wheel against PyPI metadata and its published attestation subject, file records, license and upstream fixes. Offline tests reject corrupt and substituted copies and verify exactly one local Unix socket target even with proxy settings. A disposable Codex installation loaded the plugin without a separate install, ran five busy arrivals and the next idle arrival with a simulated model, and recovered from an initially absent client. Two replicas shared the same plugin. Only active delivery requires Python 3.11+.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Supply and verify the Codex client once in the plugin. Keep the core and idle delivery independent of this dependency.
<!-- SECTION:FINAL_SUMMARY:END -->
