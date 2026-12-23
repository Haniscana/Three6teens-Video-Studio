# Three6Teens Video Studio

**Three6Teens Video Studio (John Video)** is a Python-based video creation
pipeline for producing educational, medical, ministry, and other professional
video content.

It combines AI-assisted scripting, scene planning, media retrieval, visual
assessment, voice generation, thumbnail processing, and video composition
in a modular workflow.

## Capabilities

- AI-assisted script and content generation
- Scene planning and media selection
- Automated media retrieval and visual relevance assessment
- Medical-content-aware media selection
- Text-to-speech voice generation
- Background music and intro-video support
- Thumbnail generation and assessment
- Automated video composition
- Integration with multiple AI and media providers
- Local account and credential management

Provider availability depends on the services configured by the user and
the credentials available in the local environment.

## Processing workflow

Topic → Script and Content → Scene Planning → Media Retrieval →
Visual Assessment → Asset Selection → Voice Generation →
Video Composition → Thumbnail Generation → Final Video.

The pipeline is modular; individual services can be maintained without
replacing the entire application.

## Repository layout

The main Python package is located at `john_video_package/`.

```text
john_video_package/
├── cli/
├── config/
├── gui/
├── services/
│   ├── content/
│   ├── pipeline/
│   └── thumbnail/
└── ...
assets/
README.md
pyproject.toml
requirements.txt
```

Generated videos, temporary files, databases, credentials, caches, logs,
and downloaded runtime assets are intended to remain outside the source
repository.

## Installation

Use Python in a dedicated virtual environment. Install the declared
dependencies from the repository root:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The project also provides setuptools project metadata and a command-line
entry point through `pyproject.toml`. To install the package and its
development tools in editable mode:

```bash
python -m pip install -e ".[dev]"
```

Some integrations require external API credentials, OAuth configuration,
or separately installed system software. Configure those locally; do not
commit credential files or secret values.

## Configuration and security

Keep credentials and local secrets out of version control. The repository's
ignore rules cover common sensitive files and runtime data, including:

- `.env` files
- private keys and certificates
- Google/YouTube client-secret files and token directories
- credential pickle files
- generated output, caches, logs, and downloaded assets

The application is designed to keep user credentials and runtime state in
local application-data locations rather than embedding secrets in source
code. Review local configuration and OAuth setup before using external
providers.

## Development check

To compile-check the Python package:

```bash
python -m compileall -q john_video_package
```

A successful run completes without compilation errors. This check does not
replace functional testing or validation of external provider integrations.

## Release status

This repository represents the completed source release of this version
of Three6Teens Video Studio. Future maintenance or releases may update
dependencies, integrations, and supported deployment methods.

## License

This repository is **source-available under the Three6teens Proprietary
Source-Available License**. It is not licensed under MIT, Apache-2.0,
GPL, or another OSI-approved open-source license.

The no-fee permissions include individual personal use, an individual's
own creator activity (including monetized personal creator channels), and
churches or ministries of any size using the software for their own ministry
activities. A suggested USD $10 contribution is voluntary and is not a
condition of access or use.

Commercial or other organizational use requires a separate written
commercial license. Redistribution, resale, white-labeling, bundling,
hosting for third parties, and distribution of modified versions require
separate written permission.

Read the full terms before using or distributing the software:

- [Proprietary License](LICENSE)
- [Commercial License](COMMERCIAL_LICENSE.md)
- [Distribution Permission](DISTRIBUTION_LICENSE.md)

Third-party packages, models, media, fonts, and tools remain subject to
their respective licenses and notices. Those terms are not replaced by
the project's proprietary license. A complete third-party notice inventory
must be checked against the exact dependencies and binaries included in
each packaged release.
