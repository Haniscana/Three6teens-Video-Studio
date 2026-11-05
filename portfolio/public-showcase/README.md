# Three6Teens Video Studio — Engineering Portfolio

**A Python desktop application for orchestrating AI-assisted video production.**

Three6Teens Video Studio (also known as John Video) coordinates a multi-stage workflow: content generation, scene planning, media retrieval and assessment, narration, video composition, and thumbnail preparation.

This portfolio is being prepared to give technical reviewers a meaningful view of the engineering work while keeping the complete commercial application private.

## Engineering areas

- **Python application engineering:** modular services coordinated through a desktop application and production pipeline.
- **Pipeline orchestration:** sequencing content, scene, media, audio, rendering, and thumbnail stages.
- **AI integration:** configurable external model providers for language and content tasks.
- **Media processing:** retrieval and assessment of visual assets, narration generation, and FFmpeg-based composition.
- **Reliability:** validation, fallback paths, error handling, and state management around external services.
- **Testing and delivery:** automated test coverage and Windows packaging with PyInstaller and Inno Setup.

## Project workflow

`Brief → Content generation → Scene planning → Media retrieval → Relevance assessment → Asset selection → Narration → Video composition → Thumbnail → Output`

See [the architecture overview](ARCHITECTURE.md) for the system-level view and [the engineering case study](../CASE_STUDY.md) for project context and recorded build evidence.

## Source-code access

The complete application is proprietary and remains in a private repository. This review branch is a preparation workspace, not a public source release.

Representative source files will be added only after their full implementations, imports, dependencies, licensing, and Git history have been reviewed. No artificial sample is presented as production code. The current source audit and remaining publication gates are documented in [SOURCE_AUDIT.md](SOURCE_AUDIT.md).

## Verification notes

The project record reports **333 tests passed, 0 failed, and 0 skipped** for the build prepared on 5 November 2026. This is a recorded result for that build context, not a claim of clean-machine or universal runtime validation. A clean Windows installation and representative end-to-end smoke test remain separate release checks.

## Licensing

The application is governed by the **Three6teens Proprietary Source-Available License**. It is not OSI-approved open-source software. Access to selected code for recruitment review does not grant redistribution, commercial-use, or derivative-distribution rights. Third-party components remain governed by their own licences.

Do not copy, redistribute, or reuse application source from this portfolio without the applicable written permission.

## Developer

Independent Python developer and Registered Community Health Nurse (KRCHN), focused on Python application engineering, AI/LLM integration, workflow automation, healthcare technology, and practical software delivery.

Contact: **georgekim316@gmail.com**

**Status: review draft — not approved for public release.**
