Use US English everywhere: docs, code comments, identifiers, UI text, commit messages and chat replies.

Two review agents for this folder are in `.claude/agents/` at the top of the repository: `squeeze-tester` runs every check and reports facts, `squeeze-skeptic` tries to prove a change wrong. Use both for changes that touch the servo or its protection, the power input, the board, or the files we order from; neither may change files. Confirm the skeptic's findings before acting on them. Neither covers brim, the project in the rest of the repository.
