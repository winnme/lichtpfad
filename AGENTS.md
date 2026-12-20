# Repository Guidelines

## Orchestration

The primary agent coordinates the work. Delegate implementation, testing
and investigation to subagents whenever useful to keep the main context
focused. Run independent tasks in parallel. Give each agent explicit
file ownership or a separate worktree, interfaces and acceptance criteria.
Ask for concise findings, test results and outstanding risks.

Integrate milestones in dependency order. Test each milestone and commit
it separately. Check the combined result before deployment and distinguish
hardware observations from simulations. A beta requires feature completeness.

## Keep the Why

At the start of every session, load and follow the `keep-the-why` skill
from `.agents/skills/keep-the-why/SKILL.md`. Read `.keep-the-why` and
`context/index.md`, then consult relevant topics before changing code.
Proactively record decisions and their rationale in `context/`. Ask when
unsure.

## Project Structure

- `esphome/` contains board YAML files. The `components/steinel_mesh/`
  subdirectory holds C++ firmware, Python configuration, and web assets.
- `lichtpfad_manager/` contains the Python backend and Vue/TypeScript UI
  in `src/`. Keep Manager tests in `lichtpfad_manager/tests/`.
- `home-assistant/` contains YAML packages and the dashboard popup.
- `tests/` holds gateway and web tests. Store reusable inputs in
  `tests/fixtures/`. Keep generated builds in `output/`.

## Build, Test, and Development

Run Make targets from the repository root. Match CI with Python 3.13,
Node.js 24, and ESPHome 2026.12.1. Install gateway test dependencies with
`npm --prefix tests ci --ignore-scripts`. For Manager dependencies and
Playwright Chromium setup, follow the `manager` job in
`.github/workflows/firmware.yml`.

- `make lint` validates board configurations and legacy entry points.
- `make test` runs mesh and Node.js tests, including the embedded web UI.
- `make check` runs both lint and test.
- `make build` compiles firmware for all supported boards.
- `make manager-check` checks formatting, builds the UI, and runs Node.js,
  pytest, and browser tests.
- `make manager-image manager-demo` starts the offline Docker demo at
  <http://127.0.0.1:18099>. Stop it with `make manager-demo-stop`.

## Coding Style and Naming

Use four spaces and `snake_case` for Python functions. Use two spaces for
TypeScript and YAML. Name Vue components in PascalCase, such as
`AreaView.vue`. Run Ruff and Prettier through `make manager-check`.

## Testing Guidelines

Add a regression test for each fix. Use `test_*.py` for pytest and
`test_*.cjs` for gateway web tests. Name tests for the behavior, scenario,
and expected result. Register new web scripts in `tests/package.json`.
Aim for 80% coverage on new files and 90% on critical paths where measurable.

## Commits and Pull Requests

Use short-lived `feature/*` or `fix/*` branches and Conventional Commits,
such as `fix(mesh): wait for ESPHome Bluetooth before startup`. Mark breaking
changes with `!` and a `BREAKING CHANGE:` footer.

Describe the change, link relevant issues, and list checks and boards
tested. Distinguish simulator results from hardware runs. Redact credentials
and mesh keys from logs and screenshots. Require passing CI, resolved
comments, and one approval or two for critical changes.
