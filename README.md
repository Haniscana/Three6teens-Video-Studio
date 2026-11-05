# John Video

**John Video / Three6Teens Video Studio** is an intelligent video-creation
pipeline for producing educational and professional video content.

The project combines automated scripting, AI-assisted content generation,
media retrieval, visual assessment, voice generation, thumbnail processing,
and final video composition into a modular pipeline.

## What It Does

- AI-assisted script generation
- Intelligent scene planning
- Educational and professional content workflows
- Automated media retrieval
- Visual relevance and quality assessment
- Medical-content-aware media selection
- Text-to-speech voice generation
- Background music and intro-video support
- Thumbnail generation and assessment
- Automated video composition
- Multi-provider AI integration
- Configurable account and credential management

## Architecture

The project is organized as a Python package:

```text
john_video/
├── john_video_package/
│   ├── config/
│   ├── services/
│   │   ├── content/
│   │   ├── pipeline/
│   │   ├── thumbnail/
│   │   └── ...
│   └── ...
├── assets/
├── README.md
├── .gitignore
├── pyproject.toml
└── requirements.txt
```

Generated videos, temporary files, databases, credentials, caches, logs,
and other runtime state are intentionally kept outside the source repository.

## Pipeline

The core workflow is built around several stages:

Topic → Script / Content Generation → Scene Planning → Media Retrieval →
Visual Assessment → Asset Selection → Voice Generation → Video Composition
→ Thumbnail Generation → Final Video.

The pipeline is modular, allowing individual services to be improved
without replacing the entire system.

## AI Providers

The project supports multiple AI providers where configured, including
providers used for script and content generation, reasoning and language
tasks, visual analysis, thumbnail intelligence, and other pipeline-specific
operations. Provider availability depends on local configuration and
available API credentials.

## Media and Medical Content

The pipeline can work with multiple media sources depending on scene
requirements. For medical content, media selection is designed to
prioritize medically relevant sources and visual evidence rather than
generic stock footage.

Medical media selection considers anatomical relevance, disease or
condition relevance, biological mechanisms, clinical context,
scene-specific terminology, and visual-semantic relevance.

## Configuration and Security

Credentials and local secrets must not be committed to the repository.
The project .gitignore protects items such as:

- `.env`
- `*.key` and `*.pem`
- `client_secrets.json`
- `tokens/`
- `youtube_credentials/`
- `*.pickle`

Local runtime state such as databases, caches, logs, generated output,
and downloaded assets is also excluded from version control.

When packaged, credential management is intended to use an
application-local token directory rather than embedding secrets inside
the executable.

## Installation

Create or activate the Python environment and install project requirements:

```powershell
pip install -r requirements.txt
```

The project also contains a `pyproject.toml` for Python project configuration.

## Development

Compile-check the Python package without running the production pipeline:

```powershell
python -m compileall -q john_video_package
```

A successful command produces no errors.

## Project Status

John Video is under active development and is being consolidated toward
a user-facing application architecture and packaged Windows distribution.

## License

This repository is **source-available under the Three6teens Proprietary
Source-Available License**. It is not licensed under MIT, Apache-2.0,
GPL, or another OSI-approved open-source license.

The no-fee permissions include individual personal use, an individual's
own creator activity (including monetized personal creator channels),
and churches or ministries of any size using the software for their own
ministry activities. A suggested USD $10 contribution is entirely
voluntary and is not a condition of access or use.

Commercial or other organizational use requires a separate written
commercial license. Redistribution, resale, white-labeling, bundling,
hosting for third parties, and distribution of modified versions require
separate written permission.

See:

- [LICENSE](LICENSE)
- [Commercial License](COMMERCIAL_LICENSE.md)
- [Distribution Permission](DISTRIBUTION_LICENSE.md)

Third-party components remain subject to their own licenses and notices.
The proprietary license does not override or restrict rights granted by
those third-party licenses. A complete third-party notice inventory should
be reviewed against the exact dependencies and binaries included in each
release.
