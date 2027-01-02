# Notes for Claude

What a Claude session needs to know before it works on Z9 Control Center. Read both files first:

- [guardrails.md](guardrails.md): what must and must not be done. These are the maintainer's rules.
- [learned.md](learned.md): how the project works, how to test and release it, and pitfalls that have cost time before.

Older rules of the project stay where they are and count too:

- [docs/MODULE-LAYOUT.md](../../docs/MODULE-LAYOUT.md): where a file belongs and how it is named. The [Rust agent](../../agent-rust/MODULE-LAYOUT.md) and the [Android app](../../android-app/MODULE-LAYOUT.md) have their own.
- [docs/TESTING-GUIDE.md](../../docs/TESTING-GUIDE.md): the test suite.
- [docs/CHANGELOG-GUIDE.md](../../docs/CHANGELOG-GUIDE.md): how a changelog entry is written.
- [docs/ROADMAP.md](../../docs/ROADMAP.md) and [docs/TO-TEST.md](../../docs/TO-TEST.md): what is planned, and what nobody has tried on real hardware.

## Keeping these files

- This repository is public. Nothing private goes in here: see *Private things* in the guardrails.
- Write down what stays true and is not plain from the code. What was done belongs in the changelog and the git history.
- Correct a line when it turns out to be wrong. A rule of the maintainer is changed only when the maintainer says so.
- What stands here is no permission for a single step. A release, a download or a test on somebody's device needs its own yes.
