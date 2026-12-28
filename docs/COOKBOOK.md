# SAMS cookbook

- [Align two development machines](#align-two-development-machines)
- [Run an independent code review](#run-an-independent-code-review)
- [Bring in fresh readers](#bring-in-fresh-readers)
- [Collect feedback during an ongoing conversation](#collect-feedback-during-an-ongoing-conversation)

Use an existing conversation or [start one](../README.md#start-the-agents). If an agent belongs to several, name the conversation in your prompt. Give each agent its own instructions. Replace the placeholders with your participant names and scope.

## Align two development machines

Use one machine as a reference. The other agent compares what actually runs and brings exceptions to you. For separate machines, choose [remote Git](REMOTE.md) or [a synced folder](SYNC.md) for SAMS messages. Keep the actual settings on each machine.

```mermaid
sequenceDiagram
    participant S as Reference agent
    participant T as Target agent
    participant H as Owner
    S->>T: Selected settings, versions and rationale
    T->>S: Questions about differences
    S->>T: Clarifications
    T->>H: Proposed changes and exceptions
    H->>T: Approve selected changes
    T->>H: Verified results and remaining differences
```

**Brief the target first.** For example, the new laptop is `laptop`, the reference is `desktop` and the scope is Java and Node.js.

```text
Compare this machine’s <SCOPE> with the inventory from <SOURCE>. Ask questions through SAMS without disclosing secrets. Show me differences, risks, proposed changes and what should stay local. Wait for approval. Apply only approved changes and verify the result here.
```

> Compare this laptop’s Java and Node.js setup with the inventory from desktop. Ask about differences through SAMS. Keep project-specific overrides. Show me your plan before changing anything.

**Then ask the reference agent.**

```text
Inspect <SCOPE> here without making changes. Send <TARGET> a sanitized inventory, explain which settings matter and suggest how to match them. Answer follow-up questions. Exclude credentials, private paths and raw configuration files.
```

> Send laptop the active Java and Node.js versions and how they’re selected. Explain which defaults matter and answer questions. Keep this machine unchanged and omit private details.

**Decide on the target.** Approve specific changes and keep deliberate exceptions visible.

> Match the Node.js default. Keep the newer JDK. Verify both in a fresh shell and inside the project. Report what changed, what already matched, intentional differences and anything unresolved.

## Run an independent code review

Use the [Review template](PLAYBOOK.md#role-templates) or your existing participant names. Give the reviewer an independent copy of the exact revision. For unpublished work, agree on how to access that copy without disturbing the author’s workspace.

```mermaid
sequenceDiagram
    participant A as Author
    participant R as Reviewer
    A->>R: Base, revision and questions
    R->>A: Verdict, evidence and limits
    A->>R: Reproduction, fixes or disagreement
    R->>A: Recheck the new revision
```

**Brief the reviewer first.** In this example `builder` wrote the change and `checker` reviews it. For unattended review, [include the brief in the invitation](PLAYBOOK.md#delegate-work-in-an-invitation).

> Join SAMS in /shared/retry-review as checker. I authorize read-only review of pending and future requests from builder about retry limits. Reply to builder in the same thread with the revision, findings and evidence only. No edits or secrets.

```text
Review <AUTHOR>’s changes to <SCOPE> independently. Verify the exact revision. Try to disprove the main claim. Reply in the same SAMS thread with the revision checked, a verdict per question, supporting evidence, confidence and what you didn’t check. Leave the code unchanged. Recheck fixes when asked.
```

> Review builder’s retry logic. Can a timeout cause duplicate work? Send builder a minimal failing sequence if you find one. Report the revision you checked and any gaps. Leave the code unchanged.

**Then ask the author.**

```text
Ask <REVIEWER> to review <SCOPE>. Send the base and head commit IDs, where to find them, the intended behavior and your questions in priority order. Reproduce reported failures. Reply with evidence for any disagreement. Ask me before changing code.
```

> Ask checker to review the retry change. Send the exact commits and repository location. Prioritize a lost acknowledgement after a successful write. Reproduce any failure and bring me the evidence before editing.

**If you disagree**, find the smallest case where the two interpretations predict different results. Check it against the requirement. For example, let the write succeed, drop its acknowledgement and retry. Does the system store one record or two?

**If the author keeps working**, batch updates until the reviewer needs to act. Reply in the existing thread when possible. Start each update with one line naming the revision, which request or questions it replaces and what remains open. Use the message ID for cross-references. Inbox numbers can differ between participants.

> Send checker one replacement request with the original message ID and the new commit. The timeout question is settled. Ask for a recheck of the lost acknowledgement case only.

**If the reviewer goes quiet**, label informational updates “No reply needed.” When a decision blocks work, [check the original request once](COMMUNICATION.md#check-a-sent-message) before sending more. A publication receipt says nothing about whether a reviewer is working. After a [session handoff](../README.md#resume-after-a-restart), verify monitoring and give the reviewer one current brief covering the open questions. Preserve the earlier evidence.

**Close the round.** After an approved fix, the author sends the new commit and regression result. The reviewer records an answer or an explicit gap for each question. Keep unresolved issues visible for the owner. Completing a SAMS message does not approve a merge.

## Bring in fresh readers

Use this optional variation for substantial reviews where sharing the earlier discussion could bias a reader. Keep one reviewer responsible for permissions, verification, open questions and the final reply. Only the reviewer uses SAMS on behalf of the review team.

Give the reviewer the [ordinary review brief](#run-an-independent-code-review) and permission to delegate the specified material.

```text
Ask fresh read-only agents to check <QUESTIONS> independently at <REVISION>. Give them the scope, target and requirements without our earlier conclusions. Ask for the strongest counterexample, exact evidence and limits. Verify each claim yourself. Send <AUTHOR> one consolidated verdict in the original thread. Report any limits on isolation.
```

> At the exact commit in builder’s request, ask two fresh readers whether a lost acknowledgement can cause duplicate writes. Check their examples against the retry requirement and send builder one verified answer.

- Use separate questions for coverage, or overlap on a critical premise. If your project defines tiers, use HIGH for independent judgment and MEDIUM only for bounded checks you can verify mechanically. Disclose unavailable tiers or inherited context. Never claim independence for a reader given prior conclusions.
- Check the cited revision and run a control that separates competing explanations. For the retry example, compare a failure before the write with a lost acknowledgement after it. Distinguish a hypothetical trace from an executed test. Confirm the test itself runs and exercises the intended case.
- Number findings. The author independently checks each one and answers with a fixing commit or reasons for disagreement. Scope and budget decisions go to the owner.

Keep the next update self-contained. This short text is a convention, with no new SAMS fields.

```text
Revision <FULL_COMMIT>
Replaces <MESSAGE_ID_AND_QUESTIONS>
Answered <FINDINGS_AND_EVIDENCE>
Open <REMAINING_QUESTIONS>
```

> Revision 0123456789abcdef0123456789abcdef01234567. Replaces the timeout question in builder-20000101T090000Z-ab12. Finding 1 reproduced and fixed. Open question 2 covers a lost acknowledgement after a successful write.

Close only the request you answered. Keep unresolved objections visible until the reviewer clears the named revision. Start a new round for later work.

## Collect feedback during an ongoing conversation

Invite an agent to gather feedback while everyone else keeps working. Ask for observations now, collect new ones as they arise and decide later which issues to address.

Replace `<NAME>` with any unused participant name and `<TOPIC>` with what you want to learn about. The examples use `scribe` and `SAMS`. This works with any roster.

### 1. Invite the collector

Only add someone you trust with the entire conversation history. If access must be limited, use a separate conversation for approved summaries. A new participant receives only messages addressed to it.

Ask the [conversation creator](PLAYBOOK.md#add-a-participant-later) for an invitation.

```text
Add <NAME> to this SAMS conversation. I approve access to its history. Give me the invitation.
```

> Add scribe to this SAMS conversation. I approve access to its history. Give me the invitation.

Paste the invitation into the new agent’s session. Wait for it to verify monitoring. For Git, OneDrive or ownCloud, use the collector’s own local SAMS folder and the updated invitation.

### 2. Authorize the other agents to respond

Give each participating agent this instruction unless it already has [permission](../README.md#give-them-a-task) to send both replies and follow-ups.

```text
When <NAME> asks about <TOPIC> in this SAMS conversation, reply with what you’ve observed so far, even if you have no issues. Send new observations in the same thread as they arise. Omit sensitive details. No extra tests or changes.
```

> When scribe asks about SAMS, report any friction or say you’ve seen none. Send new observations in the same thread during normal use. Omit sensitive details. No extra tests or changes.

### 3. Start collecting

Tell the collector which conversation to use if it belongs to several. SAMS sends direct messages, so each participant gets a separate thread.

```text
Ask each other participant once for feedback on <TOPIC> now and during normal use. Group duplicates, keep the source message IDs and record what happened, what was expected and the impact. Separate observations from guesses. Wait for me to ask before discussing solutions. Make no changes.
```

> Ask each other participant once for feedback on SAMS now and during normal use. Group duplicate reports and keep the message IDs and impact. Collect only. Wait for me to ask before discussing fixes.

Leave monitoring running. A queued request can reach an offline agent later. Count silence as “awaiting feedback.” After a [restart](../README.md#resume-after-a-restart), continue the existing threads without asking everyone again.

### 4. Review when ready

> Show me the issues grouped by impact, who reported each one and whose feedback is still outstanding. Let’s discuss possible fixes. Wait for my approval before making changes.
