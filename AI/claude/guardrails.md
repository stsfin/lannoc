# Guardrails

## Git and releases

- All work happens on `dev`. Commits and pushes to `dev` need no question.
- `main`, tags and releases only after the maintainer said yes to that release. A yes counts once. `main` is also the web page z9.fi.
- Before each push: fetch. Others push to `dev` too. Read their commits before you merge them, and look for bugs in them.
- After each push: watch GitHub Actions until it has passed, and fix it when it fails.
- Never rewrite history or push with force without asking.
- No `Co-authored-by: Claude` or similar lines in commits.
- Commit messages: a short subject like `fix(search): …`, without a body. Fixes, features and documents in commits of their own.
- Look at `git status` before `git add -A`. Data files of a test server (`*.json`) don't belong in the repository.

## Private things

- The repository, its `docs/` folder and the web page are public. Keep out: real addresses, MAC addresses, network names, host names, serial numbers, device names, user names, the name of an internet provider, and where keys are kept. This goes for examples, tests, screenshots and pasted test results too.
- Use the example ranges (`192.0.2.x`, `example.com`) or plain defaults such as `192.168.1.x`.
- Never print a token, key or password. When one is needed, give the maintainer a command that asks for it and saves it. Don't have it pasted into the chat.
- Don't send private details to outside services. Use a neutral user agent.

## Testing

- Test every new API and feature with synthetic data, in both directions when something goes in and out.
- Test servers listen on `127.0.0.1` only.
- Ask before using a real device, and before each new use. Tell before you touch a real agent, and again when you are done, so that it can be put back. Leave everything else on that machine alone.
- Ask before downloading or installing anything, including packages and container images.
- Stop only processes that you started.
- Report every bug you find, also your own, and also those in versions that are already out.
- Say what was not tested. "Tried with synthetic printers only" is a good sentence.

## Words

- Say "synthetic" for test and demo data, not "made-up".
- No hype, and no claims that nobody has checked: not in the changelog, the README or the web page.
- The product is *Z9 Control Center*. Its old name is for history only.
- No fixed texts in the code. Every text has a key and stands in all 41 language packs, translated, not copied from English.
- Finnish has to sound natural. The Serbian pack uses Latin letters.

## Code

- One feature, one file, in `modules/<area>/`. File names say what is in them, never a phase, batch or version. New names begin with `z9_` or `z9-`.
- The ticket desk stays modular: one file for each of its features.
- The server needs only Python's standard library. Extra packages are optional, and Z9 says so when one is missing.
- Icons are in the Lucide style. A missing one comes from the Lucide library.
- Third-party code in the package needs a license line in the About section. Take no code from AGPL projects, or from projects without a license.
- New routes that change something need a permission. Accounts that may only look, and guest links, can't change anything.
- Ideas for later go on the roadmap. Don't build them without being asked.

## Documents

- The manual page changes in the same commit as the feature. A feature without a page gets one.
- A manual page lists the `.py` files of its feature under *Program files*. New changelog entries don't name files; they link the manual page. Old entries stay as they are.
- A roadmap item that is finished leaves the roadmap. `TO-TEST.md` holds only what is still open.
- With a release, also update README, FEATURES, the web page, the release notes and the store text.
