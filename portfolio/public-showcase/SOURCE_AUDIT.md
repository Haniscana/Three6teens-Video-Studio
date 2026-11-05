# Public Source Portfolio — Source Audit and Release Gates

## Current decision

The full application repository, `Haniscana/three6teens-video-studio-build`, is confirmed **private**. Portfolio preparation is taking place on the private `portfolio-review` branch. No repository visibility has been changed and nothing has been published publicly.

## Files inspected

| File | Review result |
|---|---|
| `README.md` | Describes the application, broad workflow, configuration exclusions, and proprietary source-available licensing. |
| `LICENSE` | Proprietary source-available licence; explicitly not OSI-approved open source. |
| `COMMERCIAL_LICENSE.md` | Commercial/organizational use requires separate written permission. |
| `DISTRIBUTION_LICENSE.md` | Redistribution, republishing, bundling, and modified distributions require prior written permission. |
| `portfolio/CASE_STUDY.md` | Recruiter-facing project description and recorded test/packaging evidence. |
| `pyproject.toml` | Dependency manifest and project entry point. |
| `requirements.txt` | Broader development/runtime dependency list. |
| `.gitignore` | Excludes common secret/runtime/build paths, but an ignore rule does not prove those files were never committed. |
| `john_video_package/config/token_config.py` | Contains token path, environment-variable, registry, and account-removal logic; excluded from proposed public samples pending security review. |
| `john_video_package/services/pipeline/intelligent_orchestrator.py` | Large orchestration module with process-wide environment configuration and extensive pipeline logic; not suitable for wholesale publication. A narrow excerpt may be considered only after complete dependency and control-flow review. |

## Important limitations of this audit

The connected GitHub file interface available for this review can fetch known file paths, but it did not provide a repository tree listing or usable code-search results. Therefore the exact paths for the LLM provider, TTS, asset-selector, and test modules have **not** been established from the current inspection.

The full Git history has also **not** been enumerated or scanned. The current `.gitignore` and current file contents cannot establish that secrets were never committed in earlier revisions.

Consequently, no production source excerpt is approved for public release yet. This is deliberate: guessing module paths or copying unreviewed code would not meet the requested security and licensing standard.

## Candidate source categories — not yet approved

| Candidate | Recruiter signal | Required review |
|---|---|---|
| Pipeline orchestration | Workflow design, stage boundaries, state handling | Full module context, imports, side effects, private paths, embedded configuration |
| LLM/API integration | Provider abstraction, request/response handling, resilience | Full implementation, provider SDK licences, endpoint/configuration review |
| TTS/audio | Async integration, audio generation, fallback behavior | Full implementation, voice/provider dependencies, credentials and output paths |
| Asset retrieval/selection | Retrieval, ranking, validation, domain constraints | Full implementation, API keys, provider terms, media licensing |
| Focused tests | Test design and failure-path coverage | Confirm tests are tracked, self-contained, non-sensitive, and runnable without private fixtures |

## Required release gates

1. Enumerate the complete repository tree on the intended base commit.
2. Enumerate branches, tags, and commit history; scan every reachable revision for secrets and sensitive data.
3. Rotate any credential that was ever committed, even if later deleted.
4. Inspect candidate modules in full, including imports, called helpers, configuration, tests, and external dependencies.
5. Extract only narrow, coherent, genuinely representative code; preserve original attribution and explain any adaptation.
6. Review all third-party dependency, model, font, media, and binary licences and required notices.
7. Ensure the showcase licence does not conflict with the existing proprietary licence or imply rights that have not been granted.
8. Run the selected samples' tests in a clean environment where possible; report exact commands and results.
9. Review the final public tree and commit diff before creating or publishing a separate public repository.

## Current publication recommendation

Keep the source repository private. Use this branch as an internal preparation workspace. Do not make the current repository public. Do not publish selected code until the missing tree/history inspection and source-specific licensing/security reviews are complete.

## Next action required

Provide a repository archive or a local checkout snapshot (including the tracked source tree and Git history) for a complete source-selection and secret-history audit. Alternatively, enable a GitHub operation that can enumerate the full recursive repository tree and commit history. Once that evidence is available, select the exact source modules and tests rather than guessing paths.

**Audit status: incomplete — no source files approved for public release.**
