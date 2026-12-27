# 01 — Export

Status: approved · Created: 2026-12-26 · Spec owner: the user
Written by /interview. /build, /parallel-plan and the reviewer read it. If something changes during building, update this spec and say so in the Decision log.

## Summary

An `export` command for the reading list, for opening it in a spreadsheet. For one person who keeps their list on the command line.

## Goals and success signal

- **Goal:** get the list into a spreadsheet without copying it by hand.
- **We'll know it worked when:** the commands do what the flows below say.

## Scope

**In this version**

- `export`, and a file `books` in the project's root that runs the app

**Non-goals / later**

- Importing, other formats, choosing the file's name

## Users and permissions

One person, on their own computer. No accounts.

## Core flows

### Flow 1: export

1. With two books on the list, `export` writes `books.csv` in the folder where it's run, and prints `Exported 2 books.` With one book it prints `Exported 1 book.`
2. The file has a first line `title`, then one line for each book, in the order of the list. Every line ends in `\n`.
3. With no books, it prints `No books yet.`, as `list` does, and writes nothing.
4. A `books.csv` that's there already is replaced. Words after `export` are ignored.

### Flow 2: a short command

1. `./books list`, typed in the project's root, does the same as `npm start -- list`, and so does every other command.
2. `books` is a Node script that starts with `#!/usr/bin/env node`, and loads `src/cli.mjs`.

## Data

A book in `books.json` stays `{ "title": "Dune" }`.

## Rules and edge cases

| Situation                     | Expected behaviour                                                    |
| ----------------------------- | --------------------------------------------------------------------- |
| A title with a comma or a `"` | In double quotes, with each `"` in it doubled                         |
| `books.csv` can't be written  | Prints `Couldn't write books.csv.` and exits with 1                   |
| A command that isn't there    | Prints `Unknown command: <command>. Try add, remove, list or export.` |

## States and UX

Plain text, exactly the messages above.

## Integrations and non-functional

- **Approved packages:** none

## Deploy and operations

Nothing changes.

## Acceptance criteria

- [ ] AC1: `export` does what flow 1 and the rules say. [unit]
- [ ] AC2: `./books list` works when it's typed like that, in a fresh clone too. [unit]

## Milestones

| #   | Step                                | Satisfies | Tests that prove it  | Depends on |
| --- | ----------------------------------- | --------- | -------------------- | ---------- |
| 1   | **Export.** The `export` command    | AC1       | tests/app.test.mjs   | —          |
| 2   | **Short command.** The file `books` | AC2       | tests/books.test.mjs | —          |

## Risks and assumptions

None.

## Decision log

<!-- prettier-ignore -->
| #   | Question | Decision | Decided by |
| --- | -------- | -------- | ---------- |
| 1   | Which format? | CSV, with only the titles. | user |
| 2   | Which files may the app write? | Only `books.json`. That folder is synced to my phone, and another file in it breaks the sync. | user |
| 3   | What about words after `export`? | They're ignored. | user |

## Open questions

None.
