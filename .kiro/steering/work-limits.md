---
inclusion: always
---

# Work limits (save credits)

These rules come from the project owner and apply to every task in every spec.

## Run the tests yourself, and fix what fails

- After writing code, run the relevant checks yourself: tests for the files you changed, plus the lint and type checks that go with them (backend: `ruff check`, `ruff format --check`, `mypy`, `pytest`; frontend: `npm run lint`, `npm run check`, `npm test`). Fix failures in the same task. At checkpoints and the final task, run the full suites.
- Do not run Docker builds or open the app in a browser unless the owner asks in the current message. The owner tests those by hand.
- Report results as they are. Never claim something passes without having run it.

## Stop after 3 tries

- If the same thing (the same command, the same failing test, or the same goal) has been tried or fixed more than 3 times without success, stop. Do not try a 4th workaround or a new script.
- A shell command that hangs or does not answer after one long wait counts as a failed try.
- Stop and report: what was tried, the exact error or symptom, and what is already changed on disk. The owner will review from there.

## Shell habits (this machine)

- The shell types commands slowly. Keep foreground commands short. For long runs, write a .ps1 file, start it with the background-process tool, stream output to a log file, and read the log. Vary the command text so a finished process is not reused. Delete temporary scripts and logs when done.
- Backend Python: `backend\.venv\Scripts\python.exe`. Node may not be on PATH.

## Hand-over note

When stopping for any reason, and when a task with tests finishes, end with: files changed; commands run and their results; what was not run or not verified; the commands the owner can copy to rerun (with the working directory); the next step.

Reply in Thai.
