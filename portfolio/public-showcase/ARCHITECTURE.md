# Three6Teens Video Studio — Architecture Overview

## 1. System purpose

Three6Teens Video Studio is a Python desktop application that coordinates an AI-assisted video-production workflow. Its central engineering problem is orchestration: multiple services, external providers, media assets, and local processing steps must work together while preserving useful failure boundaries.

This document describes the system at an architectural level. It is not a complete implementation specification.

## 2. High-level workflow

```text
User brief / topic
       |
       v
Content and script generation
       |
       v
Scene planning
       |
       v
Media retrieval
       |
       v
Visual relevance / validity assessment
       |
       v
Asset selection
       |
       +----------------------+
       |                      |
       v                      v
Narration generation     Supporting media
       |                      |
       +-----------+----------+
                   |
                   v
           Video composition
                   |
                   v
          Thumbnail preparation
                   |
                   v
             Final output
```

The exact stages and available providers depend on application configuration and version.

## 3. Major architectural concerns

### Desktop application and coordination

A Tkinter desktop interface provides the user-facing workflow. Application services are separated from UI concerns so that production stages can be maintained and tested independently where practical.

### Pipeline orchestration

The orchestrator coordinates stage execution and passes project and scene state between services. It also contains media-selection and composition logic. The current orchestrator module is large and should not be exposed wholesale as a portfolio sample; a reviewer-facing excerpt should be extracted only after its dependencies and surrounding control flow have been inspected.

### AI provider integration

Language-model providers are configurable and used for content-generation and language tasks. Provider availability depends on local configuration and credentials. A public sample should demonstrate provider abstraction, request validation, response normalization, and failure handling without exposing secrets or private configuration.

### Media retrieval and selection

Media retrieval is followed by relevance and validity assessment before assets are used in a scene. Selection logic must preserve domain-specific constraints rather than treating all content categories as interchangeable. Medical media policy is one example of a domain-specific constraint in the application.

### Audio and video processing

Narration generation and video composition are separate concerns. The application uses external media-processing tooling, including FFmpeg, for composition. Bundled executables and third-party assets should not be included in a code portfolio unless redistribution rights and notices are confirmed.

### Configuration and credentials

Credentials and runtime state are intended to remain outside distributable source. The existing token configuration module contains environment-variable, token-path, and registry behavior; it is deliberately excluded from this initial portfolio draft because it is too close to sensitive credential-handling logic to publish without a dedicated security review.

### Testing and packaging

The project has an automated test suite and a Windows packaging workflow using PyInstaller and Inno Setup. The recorded test result is described in the engineering case study. Packaging success is not equivalent to clean-machine runtime acceptance.

## 4. Reliability concerns worth demonstrating in code

The strongest portfolio samples should show concrete engineering decisions rather than merely list technologies:

1. **Stage boundaries:** explicit inputs, outputs, and failure behavior.
2. **External API resilience:** timeouts, bounded retries, provider errors, and fallback behavior.
3. **Asset validation:** rejecting duplicates, invalid downloads, and unsuitable media before rendering.
4. **Resource cleanup:** temporary-file cleanup and subprocess lifecycle management.
5. **Credential isolation:** configuration references without embedding or exposing credential values.
6. **Testability:** focused tests for success paths, failure paths, and state transitions.

## 5. Proposed reviewer navigation

The intended public showcase should eventually contain a small number of reviewed source files:

- Pipeline coordination excerpt.
- Provider integration excerpt.
- TTS/audio integration excerpt.
- Media retrieval and selection excerpt.
- Focused tests for the above behavior.

These are target categories, not yet approved source files. The exact paths and excerpts must be selected after repository-tree enumeration and full-file review.

## 6. Scope and limitations

This overview is intentionally high-level. It does not claim that every stage is independently validated on every supported Windows environment. The project case study records the current test and packaging evidence and lists outstanding release checks.

**Status: review draft — not approved for public release.**
