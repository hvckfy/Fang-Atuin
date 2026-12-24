# Contributing to Fang-Atuin

Read [AGENTS.md](AGENTS.md) and [PLAN.md](PLAN.md) before choosing an issue. Work on one assigned issue per branch and keep unrelated changes separate. If an issue is unassigned, comment before starting to avoid duplicated work.

## Pull requests

- Base the branch on verified main. Include the issue link, an explanation of the actual behavior and known limits, and the affected docs. Preserve upstream MIT notice and source references.
- Use GitHub-hosted CI with the exact compiler, Fang dependency and head revision. Do not waive proof obligations or claim tests that were not run. Include actual hosted links and any external dependency review. Use disposable isolated test data only.
- Wait for complete green relevant checks and independent review before merging. Resolve review comments, update docs in the same change, and delete merged project-owned branches.
- Match stable upstream API/status/auth/backend behavior, validate using the untouched client where applicable, and keep the supported/unsupported surfaces explicit. A protocol stub is not acceptance. Performance comparisons must match behavior and resources. Ordinary PR/push CI runs proof and tests only; benchmarks require a stage 1, 3 or 5 milestone dispatch or explicit approved investigation. See the [plan](PLAN.md) and #9.
