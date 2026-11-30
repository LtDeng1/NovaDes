# NovaDes

3D CAD GUI editor and viewer based on PySide6 and powered by the **build123d** CAD kernel (supporting Linux, Windows and macOS).

NovaDes is an independent derivative of [CQ-editor](https://github.com/CadQuery/CQ-editor), extended with an AI CAD agent, FEA/SPH workflows and a rebuilt UI. Upstream CQ-editor code remains available under Apache-2.0; see [License](#license).

## Notable features

* Powered by **build123d** engine kernel
* Automatic code execution and reload
* OCCT / OCP based 3D rendering
* Navigation cube with rotation arrows
  * Always shows the current camera orientation
  * Click faces, edges or corners for one-click animated reorientation
* Graphical debugger for build123d scripts
  * Step through scripts and watch models update in real time
* Object hierarchy & topology inspector
  * Visual inspection of parts, assemblies, solids, faces, edges, vertices
* Per-object display modes
  * Show each object as shaded, transparent, wireframe, or hidden
  * Assembly hierarchy support with individual part control
* Export to various formats
  * STL, STEP, BREP, GLTF, SVG, DXF, and vector PDF drawings
* Built-in AI CAD Agent (OpenAI-compatible tool calling)
  * Reads the editor script, runtime errors and model tree
  * Writes/runs build123d scripts and repairs failures
  * Asks before writes/execution in "变更前确认" mode
  * Supports GLM, DeepSeek, Qwen, Ollama, OpenRouter and custom endpoints

## AI CAD Agent

Configure an OpenAI-compatible model from the AI panel's **配置模型** button
(Base URL, API key and model name). The agent can then inspect the current
script, write/run build123d code, read errors and object names, and export the
model. Writes and script execution are gated by the existing
"变更前确认 / 直接自动应用" switch.

Configuration and sessions live under `~/.novades/agent/`
(override with `NOVADES_AGENT_HOME`). That directory can contain API keys and
session data; it is outside this repository and must never be copied into it or
committed. See [docs/agent.md](docs/agent.md) for architecture, tools, approval
semantics and environment variables.

## Documentation

NovaDes-specific documentation lives in the repository:

* [AI CAD Agent](docs/agent.md) — architecture, tools, approval semantics and environment variables
* [Sandbox design](docs/sandbox-design.md)

The upstream [CQ-editor wiki](https://github.com/CadQuery/CQ-editor/wiki) also covers general topics:

* [Installation](https://github.com/CadQuery/CQ-editor/wiki/Installation)
* [Usage](https://github.com/CadQuery/CQ-editor/wiki/Usage)
* [Configuration](https://github.com/CadQuery/CQ-editor/wiki/Configuration)

## Getting Help

For general questions and discussion about NovaDes, please open an [issue](https://github.com/LtDeng1/NovaDes/issues) or start a [discussion](https://github.com/LtDeng1/NovaDes/discussions).

## Reporting a Bug

If you believe that you have found a bug in NovaDes, please ensure the following.

* You are running the latest version from the `main` branch or the latest release.
* You have searched the [issue tracker](https://github.com/LtDeng1/NovaDes/issues) to make sure that the bug is not already known.

If you have already checked those things, please file a [new issue](https://github.com/LtDeng1/NovaDes/issues/new) with the following information.

* Operating System (type, version, etc) - If running Linux, please include the distribution and the version.
* How NovaDes was installed.
* Python version of your environment (unless you are running a pre-built package).
* Steps to reproduce the bug.

## License

NovaDes is free software released under the **GNU General Public License, version 3** (GPL-3.0-only). See [LICENSE](LICENSE) for the full text.

NovaDes is derived from [CQ-editor](https://github.com/CadQuery/CQ-editor), which is licensed under the Apache License 2.0. The upstream license text is kept in [LICENSE-Apache-2.0](LICENSE-Apache-2.0), and attribution is recorded in [NOTICE](NOTICE).

Third-party components keep their own licenses, including OpenCASCADE (LGPL-2.1), PySide6 / Qt (LGPL-3.0 or GPL-3.0), build123d (Apache-2.0) and Noto Sans SC (OFL-1.1).
