---
id: SAMS-30
title: Provide trusted watcher software without agent-written scripts
status: Done
assignee: []
created_date: '2026-12-30T16:12:51Z'
updated_date: '2026-12-30T17:05:11Z'
field_updated_at:
  status: '2026-12-30T17:05:11.333Z'
  content: '2026-12-30T17:05:11.333Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 2000
workflow_history:
  - at: '2026-12-30T16:12:51Z'
    status: To Do
  - at: '2026-12-30T16:45:38Z'
    from: To Do
    status: In Progress
  - at: '2026-12-30T17:05:11Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4, 5]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M50, M51. The macOS login job needs trusted software independent of the conversation folder. An agent examined the plugin internals and wrote a Python program to extract the pinned scripts. Removing that program left a project-specific copy as the running job’s source.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Let the supported SAMS workflow obtain and verify the exact compatible watcher software outside the conversation. Reuse trusted local bytes without a separate checkout, network request, private API import or project-specific staging script by the agent.
- [x] #2 Keep software shared where safe on the machine. Preserve running jobs during concurrent launches, upgrades and plugin refreshes. Avoid accumulating copies per project, conversation or restart. Never bundle Python or persist an absolute interpreter path.
- [x] #3 Reject unknown, modified, redirected or partially prepared software before launch. Give a specific recovery step when trusted files are unavailable. Keep downloads subject to explicit approval.
- [x] #4 Test a fresh profile, a second conversation, concurrent use, an older running job and a failed preparation. Show that existing jobs stay intact and no agent-authored helpers or watcher installations appear in project directories.
- [x] #5 M57–M60. A pause interrupts waiting for a missing daemon without sending. Reject legacy or incompatible jobs as newly managed. Check trusted bytes on crash recovery and the installed revision at slot acquisition. Recover a stale owned registration through the skill with no guessed PID.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Review found that a scanner can wait past a pause during daemon recovery, a legacy notice stream lacks a supervisor identity, and a stopped job label can outlive the scanner. Test the negative cases alongside normal delivery.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
The approved login path verifies the installed pin, shares one immutable script tree per content digest, and starts intake under the watcher lock. Tested concurrency, tampering, interrupted staging, older copies, pause during daemon loss and recovery of a stale registration with the installed Codex client and disposable jobs.
<!-- SECTION:FINAL_SUMMARY:END -->
