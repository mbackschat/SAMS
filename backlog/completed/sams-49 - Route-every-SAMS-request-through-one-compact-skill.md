---
id: SAMS-49
title: Route every SAMS request through one compact skill
status: Done
assignee: []
created_date: '2027-01-01T12:15:54Z'
updated_date: '2027-01-01T13:00:52Z'
field_updated_at:
  status: '2027-01-01T13:00:52.780Z'
  content: '2027-01-01T13:00:52.780Z'
labels: []
milestone: m-2
dependencies: []
priority: high
type: enhancement
ordinal: 1000
workflow_history:
  - at: '2027-01-01T12:15:54Z'
    status: To Do
  - at: '2027-01-01T12:15:59Z'
    from: To Do
    status: In Progress
  - at: '2027-01-01T13:00:52Z'
    from: In Progress
    status: Done
    checked: {ac: [1, 2, 3, 4]}
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
M140, M142. Ordinary actions can load two overlapping SAMS skills. Preserve existing installs and make aliases and permission changes explicit.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Ship exactly one public skill for plugin and portable installs. Preserve the setup shortcut and all ordinary routes.
- [x] #2 Keep one guide and one command for known inputs. Guard the raw and rendered size and reject hidden reads and helpers.
- [x] #3 Preserve authority, pauses, explicit aliases, missing input questions and safe failures. Update user and contributor guidance.
- [x] #4 Compare equivalent synthetic turns on Codex and Claude with independent record checks. Record calls, excess reads, costs and limitations.
<!-- AC:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
M142, M144–M147. Compared fresh signed-in Claude and Codex turns with both layouts in synthetic folders. Claude passed ordinary work, permission inspection, ambiguous discovery, alias intake, status and refusal. With the optional rule, Codex passed the same routes including the separate retest of a pre-tool timeout. Without the rule Codex still searched project files and failed the strict budget, despite correct records. The combined guide costs more than a specialist alone. Keep calls, token counters, timeouts and the unsuccessful attempts in private trial evidence. Both installed clients also preserved a permit across /clear with local simulators.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Kept sams-setup as the sole installed skill and preserved the setup shortcut and existing names. Added checks for one guide, scoped permission decisions, exact named command syntax and read-only status.
<!-- SECTION:FINAL_SUMMARY:END -->
