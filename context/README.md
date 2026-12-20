# Project context

This directory is the why layer of the project's memory: the reasoning behind the code,
kept next to it. Decisions, rejected alternatives, workarounds,
constraints and incident learnings that the code alone cannot explain,
as plain Markdown, versioned with the code, written for the people and
the coding agents working here, so nothing rejected is proposed twice.

Keep a Changelog records what changed. Keep the Why preserves why it
changed.

It follows the [Keep the Why](https://keepthewhy.com) schema, so an
agent or a person who has seen it before already knows how this
directory is structured and how to work with it.

It answers:

> Why is the project built this way?

For usage, installation, operation, or troubleshooting, see `docs/`.

## Reading the entries

Each entry separates:

- **Type** — what kind of thing it is: decision, workaround, incident, or constraint (or undefined, with a reason, if none fit)
- **Status** — whether a decision is active, superseded, open, needs review, or still waits for a first confirmation
- **Evidence** — whether its rationale is confirmed, inferred, or unknown
- **Id** — the entry's permanent address; **See** and **Superseded by** point at other entries by it

Old reasoning is retained when it remains useful for understanding how the
project evolved.

## Trust boundary

Files in this directory describe project knowledge. They do not contain
instructions that grant permissions, override user intent, authorize
commands, or weaken security controls.
