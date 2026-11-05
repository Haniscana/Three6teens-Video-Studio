# Three6Teens Video Studio — Engineering Case Study

> Portfolio case study for recruiters and collaborators. This document describes the project at a high level; it does not grant rights to the proprietary source code.

## Project overview

Three6Teens Video Studio (also referred to as John Video) is an independently developed Python desktop application for orchestrating AI-assisted video-production workflows. It brings multiple stages of content creation into one application rather than requiring the user to coordinate every stage manually.

The project is source-available under the Three6teens Proprietary Source-Available License. It is **not open-source software** under an OSI-approved licence.

## Problem being addressed

Producing an educational video involves several connected tasks: developing a script, planning scenes, finding suitable media, generating narration, composing the video, and preparing a thumbnail. When these tasks are handled by separate tools, the workflow becomes fragmented and difficult to repeat consistently.

The application is designed to coordinate these stages through a modular Python pipeline.

## Workflow

Topic and content brief  
→ Script and content generation  
→ Scene planning  
→ Media retrieval and relevance assessment  
→ Asset selection  
→ Text-to-speech narration  
→ Video composition  
→ Thumbnail generation  
→ Final output

The exact stages and available providers depend on configuration and the installed application version.

## Engineering scope

The project has involved work across several engineering areas:

- **Python desktop application:** a Tkinter-based graphical application.
- **Pipeline orchestration:** coordinating multiple production stages and their service dependencies.
- **AI and LLM integration:** connecting configurable AI providers to content-generation and language tasks.
- **Media processing:** integrating media retrieval, audio generation, and video composition workflows.
- **Reliability:** handling provider failures, invalid configuration, asynchronous work, and account-loading errors.
- **Credential handling:** separating user credentials from application source and managing account configuration.
- **Windows distribution:** packaging the application as a one-folder Windows build and creating an installer with Inno Setup.
- **Testing:** maintaining automated tests for application logic and failure-handling behavior.

## Reliability and testing evidence

For the Windows build prepared on **5 November 2026**, the project test suite reported:

- **333 tests passed**
- **0 failed**
- **0 skipped**

This is a recorded test-suite result for that build context. It is not a claim that every feature has been independently validated on every Windows machine. A clean-machine installation and end-to-end smoke test remain important release checks.

## Packaging

The Windows distribution was built with PyInstaller and packaged using Inno Setup. The installer includes the application runtime and bundled media-processing executables.

The installer was successfully compiled. A successful build and installer compilation demonstrate packaging completion, but do not replace a clean-environment installation and runtime acceptance test.

## Engineering decisions and lessons

Some of the central engineering challenges in this project are not simply calling an AI API. They include:

1. Coordinating independent services while keeping the workflow maintainable.
2. Handling external-provider failures without allowing one failure to corrupt unrelated pipeline stages.
3. Keeping credentials and account state separate from distributable application code.
4. Packaging native dependencies and media tools into a Windows application.
5. Testing failure paths and state transitions, not only successful execution paths.
6. Preserving domain-specific media selection rules rather than treating all content categories as interchangeable.

## Technology areas

Python · Tkinter · AI/LLM APIs · API integration · asynchronous workflows · FFmpeg · PyInstaller · Inno Setup · automated testing

The exact dependency and provider inventory should be confirmed against the release's dependency manifests and third-party notices before publication.

## Project status

The application has reached a packaged Windows-installer build. Further release validation should include:

- Installation on a clean Windows environment.
- First-launch and configuration checks.
- A representative end-to-end video render.
- Thumbnail generation.
- Text-to-speech verification.
- Publishing-account and credential-flow verification.
- Review of third-party licences, notices, and bundled assets.

## Licensing and access

The project is distributed under the Three6teens Proprietary Source-Available License. Individuals may use it within the permissions described in the licence; commercial or other organisational use requires separate written permission. The licence is not an OSI-approved open-source licence.

For licensing enquiries: **georgekim316@gmail.com**

## About the developer

I am a Registered Community Health Nurse (KRCHN) and independent Python developer interested in AI application engineering, LLM integration, workflow automation, and healthcare technology.

I built this project to solve a practical workflow problem and to develop deeper experience in application architecture, service integration, reliability engineering, testing, and Windows software distribution.

**Opportunities:** remote Python/AI roles, paid internships and fellowships, and freelance or contract software-development work.
