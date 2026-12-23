# SAMS cookbook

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
