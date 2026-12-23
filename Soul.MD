# Soul.MD — the principles (soul) of zfoldersize

**Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7) · **Version:** 1.1.0

This file records what the project values, so future changes stay aligned with
its purpose — not just what the code does, but how it should behave toward
people's files.

## 1. The user's files are sacred

- Nothing is deleted, moved or overwritten by merely looking at it.
- Marking in the GUI is a **simulation**; `classify` is read-only; `archive` is
  a dry run unless the user explicitly passes `--apply` or confirms in the GUI.
- No overwriting existing files. No automatic cleanup, no automatic formatting,
  no automatic `pm clear`.
- Keepsakes first: `PERSON` photos and unreadable images always stay in place.
- There is no undo, so the dry run, manifest and journal are not optional
  "nice to haves"; they are the safety net.

## 2. Local-first, private by default

- The base app uses only the Python standard library.
- The optional image sorter runs on the local CPU, offline, deterministically;
  it has no generative output and no cloud calls during classification.
- Models are downloaded from their upstream publishers and verified by size
  and SHA-256; model weights are not committed to this repository.
- Photos and manifests contain personal paths. Do not treat them as public
  source code or commit them to this repo.

## 3. Honest about limits

- Logical sizes can differ from Windows Explorer; hard links may be counted
  more than once.
- CLIP zero-shot guesses categories; YuNet can miss or falsely detect faces.
  The labels are a decisive heuristic, not ground truth.
- This is not an identity/face-recognition system.
- Tests must not require network, model downloads or third-party packages; CI
  stays lightweight and cross-platform.
- Documentation states the real license situation and credits the upstream
  models and the AI models that contributed.

## 4. Clear boundaries and simple parts

- A module should do one thing: scan, plan, execute, render, classify/archive,
  present.
- The CLI must be scriptable: JSON on stdout, status on stderr, meaningful exit
  codes.
- The GUI must stay responsive: slow work runs in a background thread and
  reports progress.
- A new feature should be additive and opt-in when it costs dependencies; the
  zero-dependency core must keep working.
- Prefer boring, auditable code over clever magic.

## 5. Respect the person using it

- Show real disk numbers and projected effects; explain when a move on the
  same drive frees no space.
- Ask before doing something permanent; make the safe choice the default.
- Keep the UI wording plain and honest.
- Credit work: MIT license text, third-party notices, `AI.md` model name and
  date, and the original Hy4 flash baseline note.

## 6. What this project will not become

- Not a stealth file shredder, cleaner, or background daemon.
- Not a cloud photo service or identity tracker.
- Not a tool that hides destructive actions behind a single ambiguous click.
- Not dependent on a proprietary runtime for its core functionality.

## 7. Short pledge

> Measure first. Simulate first. Keep a way back. Move only what the user
> asked to move. Leave the person photos and the unreadable files alone. Tell
> the truth in the docs and the license notices.

Short Thai version of the same pledge (also in `README_TH.md`): measure first
→ simulate/dry run first → keep evidence (manifest/journal) → do only what the
user asked → never delete, move or overwrite without consent → person photos
and unreadable files always stay in place → local-first → state limits and
licenses honestly.
