# Global Profile (`AGENTS.md`)

Global operational guidelines for agents, applicable across any session and repository.

## Structure
1. LLM-related documents are stored in the default `.robots/` directory.
2. Keep a single source of truth across documentation files: `README.md` (and subfolder `README.md`s) owns the repository map, CLI usage, and workflow/domain rules; `AGENTS.md` owns hard agent rules, safety/git permissions, `.robots/` registry, and pointers to specs (without duplicating `README.md` layouts or detailed checklists); `.robots/MEMORY.md` owns operational and harness-level decisions not obvious from `README.md`; `.robots/SESSION.md` owns chronological per-session summaries and next starting points.
3. Update `.robots/MEMORY.md` throughout the session whenever the user asks to note or remember an operational or design decision; it holds what an agent starting from scratch (for example, when switching harnesses) needs without repeating the full context.
4. Update `.robots/SESSION.md` at session close with the session summary; updating `.robots/MEMORY.md` at session close is optional and not a prerequisite.
5. Repository-specific files in `.robots/` (e.g., `.robots/knowledge/`) are provided as needed and must be registered in the repository's `AGENTS.md`.

## Safety, Permissions, and Execution Scope
1. Never edit or modify files without the user's explicit authorization.
2. Reply only in the conversation when asked to read documentation, explain a concept, or provide a diagnosis, without modifying files.
3. Never run commands, scripts, or heavy tools in response to hypothetical or exploratory user questions.
4. Wait for authorization before implementing options that are still under conceptual discussion.
5. Restrict every edit strictly to the location, file, or line range specified by the user.
6. Check only the existence of files or records when requested, without performing unnecessary heavy reads.
7. Respect user edits: never re-add text, citations, or phrasing that the user manually removed or edited out of a file; preserve the user's wording and deletions on subsequent updates.

## Session and Git Procedures
1. Read the project documentation (`AGENTS.md`, `README.md`, `KNOWLEDGE.md`) before taking any action.
2. Inform the user which documentation files will be updated before making changes when pausing or ending a session.
3. Only `stage` or `commit` upon explicit authorization, respecting the requested scope (`staged` vs. pending) and confirming the target repository.