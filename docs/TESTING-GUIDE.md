# How to test before a push

For everybody who changes the code of Z9, people and AI assistants. A change is finished when the **full** test suite passes, not when its own new tests pass.

Why: most breakage shows up in another feature than the one you changed. The changes of step 7 came with 24 tests that all passed, while 9 older tests failed. One line in the router had changed the answer of every device that refuses a sign-in.

## The short version

```
py -3 tests/run_all.py
```

It has to end with this line:

```
ALL TESTS PASSED
```

Anything else means: do not push. On Linux and macOS write `python3` in place of `py -3`. Nothing has to be installed.

## Step by step

1. **Get the newest `dev`** with `git pull`. Read what is new, so that you do not undo it.
2. **While you work**, run only the files you need:
   ```
   py -3 tests/run_all.py test_router test_network_devices
   ```
3. **Write tests for your change** (see below).
4. **Update the lists**, if you added or removed something on purpose:

   | You changed | Run |
   | --- | --- |
   | An API route | `py -3 tests/route_inventory.py --update` and `py -3 scripts/generate_api_reference.py` |
   | A card, button, field, address or saved setting of the page | `py -3 tests/page_inventory.py --update` |

   Then read the change in the list with `git diff tests`. A line that is gone and that you did not mean to remove is a bug.
5. **Commit, then run the full suite** on exactly what you will push. After another change, however small, run it again.
6. **Push to `dev`** and wait for the checks on GitHub. The work is done when they are green. If one is red, fixing it comes before anything else.

## When a test fails

- **Read it before you change it.** An older test describes how Z9 is meant to work. First assume that your change is wrong, not the test.
- **Change an old test only when the new behavior is wanted**, and say so in the commit: what it did before, what it does now, and why. Look for what else relies on the old behavior.
- **Never delete, skip or loosen a test** to get a green run.
- **"It has nothing to do with my change" has to be shown.** Run the same test on `dev` without your change. If it fails there too, report it.
- **A test that fails only sometimes** is a bug as well. Report it, do not just run it again until it passes.

A traceback in the output of a test that passes is fine: some tests cause an error on purpose. Only the last line counts.

## What a good test looks like

- **It calls the feature the way it is used.** For a route that is HTTP, with `LiveServerCase` from `tests/live_server.py`. A test that only looks for a word in a source file proves nothing about what the program does.
- **It checks the result**, not only that the answer was 200: read the value back, or look at the file or the message that was sent.
- **Both directions** for everything that goes in and out: save and load, export and import, encrypt and decrypt, send and receive. *Example: numbers were removed from an exported bundle, and that was tested. Nobody tested the import, and it erased the saved ones.*
- **What must not happen** as well: no sign-in, wrong role, wrong type, empty, too long, device offline.
- **It fails without your fix.** Undo the fix once and see the test go red.
- **Synthetic data only.** Addresses from `192.0.2.0/24`, `198.51.100.0/24` or `203.0.113.0/24`, names such as `Synthetic NAS`. Never a real address, name, key or password, and never a request to a real device or the internet.
- **It leaves nothing behind**: temporary folders, and settings put back.
- **It runs on Windows and Linux.** GitHub tests on Linux only, so a failure on Windows is seen only on your computer.

Name the file after the feature (`test_rack_sensors.py`), never after a step, phase or version. Start it with `import _paths  # noqa: F401`.

## What the suite does not see

- **How the page behaves.** After a change to a script or style, open the page, use what you changed, and look at the console of the browser. Do it in English and in one other language. After a change of what loads when, run `tests/page_check.js` before and after: it walks through all tabs and lists what is there.
- **Texts in 31 languages.** The tests see that a key exists in every pack, not whether the text is right. Every text on the page goes through `t("key", "English text")`, and the key has to exist: with a wrong key everybody sees English.
- **The Rust agent and the Android app.** They are built and checked on GitHub only.
- **Real devices.** If something was tried only with synthetic data, say so.

## What to report when you are done

- The last two lines of the full run, copied, not described: `… tests, … skipped, … s` and `ALL TESTS PASSED`.
- Old tests you changed, and why.
- What you did not test.
- Bugs you found on the way, your own too.

If you did not run the full suite, say that. Never write that tests pass when you have not seen it.
