# John Video

**John Video** is an intelligent video-creation pipeline for producing educational and professional video content.

The project combines automated scripting, AI-assisted content generation, media retrieval, visual assessment, voice generation, thumbnail processing, and final video composition into a modular pipeline.

## What It Does

John Video is designed to automate the major stages involved in producing a finished video:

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
│   ├── background_music/
│   ├── intro_videos/
│   └── scripting command.txt
├── README.md
├── .gitignore
├── pyproject.toml
└── requirements.txt

Generated videos, temporary files, databases, credentials, caches, logs, and other runtime state are intentionally kept outside the source repository.

Pipeline

The core workflow is built around several stages:

Topic
  ↓
Script / Content Generation
  ↓
Scene Planning
  ↓
Media Retrieval
  ↓
Visual Assessment
  ↓
Asset Selection
  ↓
Voice Generation
  ↓
Video Composition
  ↓
Thumbnail Generation
  ↓
Final Video

The pipeline is modular, allowing individual services to be improved without replacing the entire system.

AI Providers

The project supports multiple AI providers where configured, including providers used for:

Script and content generation
Reasoning and language tasks
Visual analysis
Thumbnail intelligence
Other pipeline-specific AI operations

Provider availability depends on the local configuration and available API credentials.

Media Sources

The pipeline can work with multiple media sources depending on the scene requirements.

For medical content, media selection is designed to prioritize medically relevant sources and visual evidence rather than simply selecting generic stock footage.

Medical Content

John Video includes specialized logic for educational medical content.

Medical media selection considers:

Anatomical relevance
Disease or condition relevance
Biological mechanisms
Clinical context
Scene-specific terminology
Visual-semantic relevance

The system is designed to prefer specific medical entities and mechanisms over generic or unrelated imagery.

Assets

The repository contains only project assets that are intentionally part of the application.

Current tracked media includes:

assets/
├── background_music/
│   ├── Care (2).easy.mp3
│   ├── Care (4).easy.mp3
│   └── background_music.mp3
└── intro_videos/
    └── 1.mp4

Runtime asset state and downloaded/generated media are excluded from Git.

Configuration and Security

Credentials and local secrets must not be committed to the repository.

The project .gitignore protects items such as:

.env
*.key
*.pem
client_secrets.json
tokens/
youtube_credentials/
*.pickle

Local runtime state such as databases, caches, logs, generated output, and downloaded assets is also excluded from version control.

When the application is packaged, credential management is intended to use an application-local token directory rather than embedding secrets inside the executable.

Installation

Create or activate the Python environment and install the project requirements:

pip install -r requirements.txt

The project also contains a pyproject.toml for Python project configuration.

Development

Compile-check the Python package without running the production pipeline:

python -m compileall -q john_video_package

A successful command produces no errors.

Project Status

John Video is under active development.

The project is currently being consolidated toward a clean application architecture, with the long-term goal of providing a user-facing interface and distributing the application as a packaged executable.

The repository intentionally excludes development-only test applications, runtime databases, generated output, local caches, credentials, and other machine-specific state.

License

No public license has been assigned to this repository at this time.
