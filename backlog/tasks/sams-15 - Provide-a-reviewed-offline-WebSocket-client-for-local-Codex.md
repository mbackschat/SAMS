---
id: SAMS-15
title: Provide a reviewed offline WebSocket client for local Codex
status: In Progress
assignee: []
created_date: '2026-12-28T23:51:54Z'
labels: []
dependencies: []
priority: high
type: feature
ordinal: 5000
workflow_history:
  - at: '2026-12-28T23:51:54Z'
    status: In Progress
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M28. A clean user needs active local Codex delivery without a global install, manual dependency choice, per-conversation environment or setup network request. Reviewers need verifiable provenance and an accurate explanation of the client.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Ship a portable client with the plugin only. Keep the core usable with the standard library and no change to global Python or other agent workflows.
- [ ] #2 Check exact content before import and verify package provenance, license, source behavior, advisory coverage and failure paths. Document the boundary in the plugin and public guides.
- [ ] #3 Exercise clean offline setup, plugin reuse, per-user isolation, tampering, explicit opt-out, compatible upgrades and active plus idle delivery with disposable Codex profiles.
<!-- AC:END -->
