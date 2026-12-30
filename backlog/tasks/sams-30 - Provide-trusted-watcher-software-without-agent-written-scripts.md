---
id: SAMS-30
title: Provide trusted watcher software without agent-written scripts
status: To Do
assignee: []
created_date: '2026-12-30T16:12:51Z'
labels: []
milestone: m-1
dependencies: []
priority: high
type: bug
ordinal: 2000
workflow_history:
  - at: '2026-12-30T16:12:51Z'
    status: To Do
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M50, M51. The macOS login job needs trusted software independent of the conversation folder. An agent examined the plugin internals and wrote a Python program to extract the pinned scripts. Removing that program left a project-specific copy as the running job’s source.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Let the supported SAMS workflow obtain and verify the exact compatible watcher software outside the conversation. Reuse trusted local bytes without a separate checkout, network request, private API import or project-specific staging script by the agent.
- [ ] #2 Keep software shared where safe on the machine. Preserve running jobs during concurrent launches, upgrades and plugin refreshes. Avoid accumulating copies per project, conversation or restart. Never bundle Python or persist an absolute interpreter path.
- [ ] #3 Reject unknown, modified, redirected or partially prepared software before launch. Give a specific recovery step when trusted files are unavailable. Keep downloads subject to explicit approval.
- [ ] #4 Test a fresh profile, a second conversation, concurrent use, an older running job and a failed preparation. Show that existing jobs stay intact and no agent-authored helpers or watcher installations appear in project directories.
<!-- AC:END -->
