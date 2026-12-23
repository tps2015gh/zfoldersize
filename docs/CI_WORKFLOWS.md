# Understanding GitHub Actions — "All workflows"

## Short answer

**I do not run on GitHub.** This document was written during the v1.0.0
baseline by **Hy4 flash** (`opencode-go` / `hy4-flash`), an AI assistant running
locally in OpenCode on your PC. The v1.1.0 update (2026-12-24) was prepared by
**DeepSeek V4.1 Flash 1214** (`opencode-go` / `deepseek-v4.1-flash`).

GitHub only runs one automated job, defined in this file:

```
.github/workflows/tests.yml
```

It is called **`tests`**. Nothing else in the repository executes on GitHub.

---

## Where you saw it

In the repo, click the **Actions** tab. The left sidebar has **All workflows**.
Choosing it lists every run of every workflow file. You saw two runs named
"Add AI model attribution and honest project assessment to README":

| # | Trigger | Commit | Result |
|---|---|---|---|
| 2 | push of tag `v1.0.0` | `84a2548` | failed |
| 1 | push to `master` | `84a2548` | failed |

Both failed for the same two reasons described below. They were **test/config
bugs**, not a broken application on Windows.

---

## What the workflow actually does

```yaml
name: tests

on:
  push:
  pull_request:

jobs:
  test:
    runs-on: ${{ matrix.os }}
    strategy:
      matrix:
        os: [ubuntu-latest, windows-latest]
        python-version: ["3.10", "3.12"]
        include:
          - os: windows-latest
            python-version: "3.9"
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
      - run: python -m unittest discover -s tests -v
```

### 1. Triggers (`on:`)

- **push** — any commit pushed to any branch (including tags).
- **pull_request** — any PR targeting the repo.

That is why one run appeared for `master` and another for `v1.0.0` — the same
commit was pushed twice.

### 2. Job matrix (`strategy.matrix`)

GitHub starts one virtual machine per combination:

| OS | Python | Purpose |
|---|---|---|
| `ubuntu-latest` | 3.10 | Linux compatibility |
| `ubuntu-latest` | 3.12 | Linux compatibility |
| `windows-latest` | 3.10 | Windows compatibility |
| `windows-latest` | 3.12 | Windows compatibility |
| `windows-latest` | 3.9 | Minimum supported version |

`fail-fast: false` means one failure does not cancel the others, so you see all
results.

### 3. Steps

1. **Checkout repository** — copies your code into the VM.
2. **Set up Python** — installs the matrix Python version.
3. **Run unit tests** — executes `python -m unittest discover -s tests -v`
   (16 tests covering scanner, planner, HTML, preflight, MERGE and progress).

No GUI is opened and no files are deleted/moved by CI — the tests use
temporary folders only.

### 4. The badge

The badge at the top of `README.md`:

```
[![Tests](.../actions/workflows/tests.yml/badge.svg)](.../actions/workflows/tests.yml)
```

shows green when the latest run passed, red when it failed.

---

## Why the first two runs failed

### Failure A — platform-dependent test (1 of 16 tests)

`test_simulate` used `os.path.splitdrive()` to get the drive name. On Windows
that returns `E:\`; on Linux it returns `""`. The project's own helper
`utils.drive_of()` returns `/` on Linux. The assertion therefore failed on
Ubuntu with `0 != 1000`.

**Fix:** the test now calls `drive_of(...)` instead of `os.path.splitdrive(...)`.

### Failure B — Python 3.9 unavailable on the newest Ubuntu image

`ubuntu-latest` now points to Ubuntu 26.04, and `actions/setup-python` could
not find Python 3.9 there:

```
The version '3.9' with architecture 'x64' was not found for Ubuntu 26.04.
```

**Fix:** the matrix now tests 3.10/3.12 on both OSes, plus 3.9 on Windows,
where it is available. The project still supports Python 3.9+.

---

## What happens next

Every new push creates a **new** run. Once the fixed workflow is pushed, the
badge turns green when all five matrix jobs pass. Old failed runs stay in the
history — that is normal and useful for debugging.

---

## สรุปภาษาไทย

- ฉัน (AI) **ไม่ได้รันบน GitHub** — ฉันรันใน OpenCode บนเครื่องคุณ
- GitHub รันไฟล์เดียวคือ `.github/workflows/tests.yml` ชื่อ workflow ว่า `tests`
- กด **Actions → All workflows** เพื่อดูประวัติการรัน
- สาเหตุที่รันแรก failure:
  1. การทดสอบใช้ `os.path.splitdrive()` ซึ่งบน Linux ได้ค่าเป็นสตริงว่าง → แก้เป็น `drive_of()`
  2. Python 3.9 ไม่มีใน `ubuntu-latest` (Ubuntu 26.04) → เปลี่ยนเป็น 3.10/3.12 บน Linux และ 3.9 บน Windows
- หลัง push แก้ไขแล้ว รันใหม่จะผ่านและ badge เป็นสีเขียว
