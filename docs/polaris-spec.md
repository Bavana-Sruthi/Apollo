# POLARIS: v0.1.0-alpha

What was found, what was decided and what is to be done. The specification itself is at the end, word for word.

## Audit, 25 December 2026

What was already good and stays: the engines and their isolation, one page at a time, append-only history, a sandboxed frame
without scripts for every page, scripts that stop only what they started, tests with a database of their own.

| Finding | Weight | What is done |
|---|---|---|
| Any website open in the same browser could send NEXUS commands that need no body (`unseal`, `listen`, `release`), and by DNS rebinding could read everything | security | A guard checks the `Host`, `Origin` and `Sec-Fetch-Site` of every request |
| No backup, export or import. `docker compose down -v` would be the end of everything | data | Phase 8 |
| Settings live in `.env` and need a restart. Nothing shows what is wrong, except `/health` | usability | Settings and diagnostics, live |
| If NEXUS or Ollama dies, nobody notices. The start scripts are for Windows only | reliability | One launcher for all systems, which stays and restarts what fell over |
| The interface needs a Node server, though it does everything in the browser | memory | Plain files, served by NEXUS |
| A page being written cannot be stopped | usability | *Let it go* |
| No bookmarks, shortcuts, fullscreen, sound or first-run help | usability | Phases 3 to 5 |
| Three palettes without a system: chart blue, enamel, and the paper of the journal. Eight equal buttons in one row. Sizes and buttons are written out again in each component | design | [design-system.md](design-system.md) |
| Suggestions in the address bar are only the founding sites | usability | Pages, bookmarks and searches as well |
| Every mystery has the same three parts | content | Phase 7 |
| People repeat themselves and invent figures. New editions invent figures | content | Checked by rules, without the model |
| A lost signal has to be sought again from nothing | reliability | Keeps the stages that came through |

## Baseline

The same laptop as in the [benchmarks](benchmarks-06.md): 16 GB, RTX 3050 with 4 GB.

| | |
|---|---|
| NEXUS ready | 1.8 s, 55 MB (private memory) |
| Node server for the interface | 1.8 s, 101 MB, 2 processes |
| PostgreSQL | 38 MB in its container. Docker Desktop's virtual machine takes about 1.5 GB, whatever runs in it |
| qwen3:4b, loaded on the GPU | about 4 GB set aside, 800 MB of it in memory |
| Interface, built | 1.3 MB |
| A page, a letter, a universe, a mystery | 14 to 20 s, 5 s, 60 to 90 s, 0.1 s |

## Packaging: decided

The three ways were tried with the real interface and the same NEXUS. "Private memory" of all processes that belong to it.

| | In a window of a browser that is running | Tauri | Electron |
|---|---|---|---|
| Memory for the window | **39 MB**, one process | about 240 MB, 7 processes | 191 MB, 4 processes |
| Without a browser running | 471 MB with a new profile of Edge | the same 240 | the same 191 |
| To download | nothing | about 10 MB, and WebView2, which Windows has | about 375 MB unpacked |
| First page shown | not measured | 1.9 s | 1.2 s |
| GPU for the model | not affected | some of the 4 GB go to a second browser engine | likewise |
| FastAPI, PostgreSQL, Ollama | started by a launcher | started by a launcher inside it | started by a launcher inside it |
| Linux and macOS | any browser | three engines to test, one of them old on some Linux | one engine, three builds, signing |
| Upkeep | none | Rust, and a second language for one window | a new Chromium every few weeks, for security |
| Security | the browser's own sandbox, and always up to date | good, with a bridge that has to be kept closed | good if set up with care, with Node next door |

Tauri was not built, as Rust is not installed and would have had to be. What was measured is a window of WebView2, the engine Tauri
uses on Windows, less the 63 MB of the Python program that opened it. Neither Tauri nor Electron would remove the need for
PostgreSQL and Ollama, which is the hard part of installing ELSEWHERE, and neither makes anything faster.

**ELSEWHERE runs in the browser that is there, in a window without tabs or address bar** (Edge, Chrome, Chromium or Brave: `--app`),
or in an ordinary tab of any other. NEXUS serves the interface, so two servers become one, and Node is needed only to build a release.
Next to the model there are about 500 MB to spare on this laptop. Electron would take over a third of that.

It is reconsidered if ELSEWHERE ever needs something a browser cannot do.

### PostgreSQL stays in Docker

A PostgreSQL without Docker would save about 1.5 GB, more than everything else here together. But pgvector is not published in a
form that can be installed on Windows without compiling it, and moving everybody's archive to another server right before a
first release is a risk to data for the sake of memory. It is the first thing to look at after the alpha.

## Plan

Each step is tested and committed by itself.

1. Guard, interface served by NEXUS, this document.
2. Backup, restoring, export and import, with their own checks.
3. Settings, diagnostics, bookmarks, stopping a page. Engines: GENESIS, ANOMALY, ECHO, CANON, WEAVER.
4. Launcher with recovery, installation, release archive.
5. Design system, then every screen by it. Onboarding, sound, shortcuts.
6. Measurements against the targets, long sessions, the real model without the internet.
7. Documents for the release.

## Where it stands

| Phase | | |
|---|---|---|
| 1 Audit | done | above |
| 2 Design system | done | [design-system.md](design-system.md), every screen |
| 3 Experience | done | Sound is made in the browser and off at first |
| 4 Browser | done | |
| 5 First visit | done | Docker, Ollama and uv are still programs of their own, installed by the installer after asking |
| 6 Settings | done | The graphics card is only shown if it is one of NVIDIA's |
| 7 Engines | done | |
| 8 Data | done | |
| 9 Security | done | The release is not signed |
| 10 Packaging | done | Tauri was measured by way of WebView2 and not built |
| 11 Targets | all met | [benchmarks-07.md](benchmarks-07.md) |
| 12 Quality | all but one | The test with the whole computer disconnected needs somebody to pull the plug |
| 13 Release | prepared | Not published. It has a licence since [milestone 08](first-light.md), and needs a second computer to try it on, and approval |

What is left out on purpose: accounts, updates over the network, telemetry, plug-ins.

---

# ELSEWHERE — Milestone 07: POLARIS

## Objective

Transform ELSEWHERE from a functional engineering project into a premium, immersive, reliable and distributable multiverse browser.

All core engines are implemented. This milestone focuses on product quality, usability, stability, security and distribution rather than introducing additional major engines.

Target release: v0.1.0-alpha.

## Phase 1 — Repository and architecture audit

- Verify milestone-06 is merged into local main.
- Preserve all existing commits.
- Create or continue milestone-07.
- Audit the existing frontend, backend, database and startup scripts.
- Identify incomplete features, technical debt and performance bottlenecks.
- Establish baseline memory consumption, startup latency and inference performance.
- Preserve all 482 backend tests and both browser tests.
- Do not push remotely.

## Phase 2 — Premium design system

Create a distinctive visual identity for ELSEWHERE.

Design direction:
- Deep midnight blue and charcoal backgrounds.
- Restrained gold, ivory and celestial accents.
- Sophisticated editorial typography.
- Astronomical observatory and retro-futuristic instrument aesthetics.
- Subtle, meaningful animations.
- Strong visual hierarchy and generous spacing.
- Consistent icons and interaction patterns.
- Responsive layouts and accessible contrast.

Avoid:
- Generic AI dashboards.
- Excessive glassmorphism.
- Excessive gradients.
- Neon cyberpunk clichés.
- Unnecessary cards and decorative elements.
- Heavy animations that affect performance.

Preserve each fictional website's individual visual identity through LOOM.

## Phase 3 — Immersive experience

- Refine the universe discovery sequence.
- Improve the interactive star chart and multiverse atlas.
- Introduce smooth transitions between universes.
- Display meaningful generation progress.
- Create atmospheric loading and empty states.
- Improve the Chronicle and discovery journal.
- Provide optional ambient audio and subtle interaction sounds.
- Support reduced-motion preferences.
- Make discoveries feel mysterious and rewarding.
- Clearly identify the experience as fictional without disrupting immersion.

## Phase 4 — Browser functionality

Audit existing implementations before adding or modifying features.

Ensure support for:
- Persistent tabs.
- Back and forward navigation.
- Bookmarks.
- Browsing history.
- Recently visited universes.
- Session restoration.
- Address bar suggestions.
- Keyboard shortcuts.
- Fullscreen exploration.
- Search integration.
- Page editions and historical versions.
- Clear error and retry states.
- Cancellation of unnecessary generation tasks.

## Phase 5 — First-time user experience

Create guided onboarding that:
- Detects available hardware.
- Checks Docker, Ollama and required dependencies.
- Checks local model availability.
- Explains initial model downloads and storage requirements.
- Configures appropriate resource settings.
- Guides users through their first universe discovery.
- Explains offline functionality.
- Allows experienced users to skip onboarding.

Users should not need to understand Python, PostgreSQL, Docker or terminal commands to operate ELSEWHERE after installation.

## Phase 6 — System settings and diagnostics

Provide settings for:
- Local model selection.
- GPU and CPU inference modes.
- RAM and VRAM monitoring where supported.
- Model context limits.
- Prefetching.
- Idle model unloading.
- Universe time progression.
- Animation preferences.
- Audio preferences.
- Storage management.
- Application service status.
- Diagnostic logs.
- Recovery and restart controls.

Retain adaptive memory management and automatic GPU recovery.

Do not continuously load multiple large models.

## Phase 7 — Existing engine refinement

GENESIS:
- Improve recovery from failed universe generation.
- Preserve deterministic seeds and universe identities.

WEAVER and LOOM:
- Improve website diversity.
- Preserve established site identities.
- Maintain compact structured generation.

CANON:
- Improve contradiction detection.
- Prioritize deterministic validation of numerical and temporal facts.
- Benchmark improvements against held-out data.

ORACLE:
- Preserve search performance and universe isolation.

ECHO:
- Reduce repeated sentences and unsupported numerical claims.
- Preserve knowledge boundaries and character memory.

CHRONOS:
- Preserve deterministic replay.
- Improve event variety where practical.

ANOMALY:
- Introduce additional mystery structures beyond the existing who/order/location pattern.
- Preserve deterministic solvability.
- Ensure failed hidden-universe generation can be retried without losing progress.
- Do not allow accidental cross-universe knowledge leakage.

Avoid major engine rewrites.

## Phase 8 — Data protection

Implement:
- Complete archive backup.
- Archive restoration.
- Individual universe export and import.
- Versioned export formats.
- Integrity validation.
- Safe database migrations.
- Recovery after unexpected shutdown.
- Explicit confirmation before destructive actions.
- Protection against duplicate or conflicting imported universes.

Test restoration using scratch databases.

The original Dream Economy must remain unchanged.

## Phase 9 — Security audit

- Sanitize generated website content.
- Prevent script injection.
- Prevent unsafe navigation.
- Restrict unintended external network requests.
- Audit local API exposure.
- Audit dependencies for known vulnerabilities.
- Verify no secrets are committed.
- Validate imported archive data.
- Apply reasonable input and resource limits.
- Ensure application shutdown only terminates application-owned processes.
- Protect user data and local archives.

Do not expose local services publicly by default.

## Phase 10 — Desktop packaging and installation

Compare three approaches:

1. Existing browser-based delivery with a local launcher.
2. Tauri desktop application.
3. Electron desktop application.

Evaluate:
- RAM consumption.
- Startup time.
- Installer size.
- GPU compatibility.
- Integration with FastAPI, PostgreSQL and Ollama.
- Windows compatibility.
- Linux and macOS portability.
- Maintenance complexity.
- Offline operation.
- Security implications.

Benchmark practical prototypes where necessary.

Do not choose Electron or Tauri merely because they are popular. Select the approach that best suits ELSEWHERE's resource constraints.

Document the decision before implementing the final packaging approach.

Create a reliable Windows installation and startup workflow with dependency checks, application-owned process management and understandable error messages.

Do not silently install large dependencies or models without user approval.

## Phase 11 — Performance targets

Use existing measured performance as the baseline.

| Operation | Target |
|---|---|
| Cached website loading | Under 200 ms |
| Normal search | Under 100 ms |
| Search across 10,000 pages | Under 200 ms |
| Character first response | Under 2 seconds with warm model |
| Complete character response | Under 5 seconds for typical replies |
| New website generation | Under 30 seconds with warm model |
| Universe creation | Under 90 seconds |
| Ten-year simulation | Under 2 seconds |
| Mystery generation | Under 500 ms |
| Atlas with 1,000 universes | Under 200 ms |

These are benchmark targets, not guaranteed limits. Report cold-start results separately.

Measure:
- Frontend memory.
- Backend memory.
- PostgreSQL memory.
- Ollama RAM and VRAM.
- Total application memory.
- CPU utilization.
- GPU utilization.
- Startup time.
- Disk usage.

Optimize regressions without sacrificing reliability or content quality.

## Phase 12 — Quality assurance

Preserve all existing tests and add coverage for:
- Installation and startup.
- Onboarding.
- Session restoration.
- Backup and recovery.
- Export and import.
- Generated content security.
- Resource pressure.
- GPU recovery.
- Offline operation.
- Large archives.
- Extended browsing sessions.
- Mystery solvability.
- Universe isolation.
- Keyboard navigation.
- Unexpected shutdowns.

Use scratch databases and application-owned processes for destructive or failure-recovery tests.

Do not deliberately exhaust system memory.

Distinguish real-model tests from stand-in tests and network-isolated tests from whole-system offline tests.

## Phase 13 — Release preparation

Prepare:
- README.md.
- Installation guide.
- User guide.
- Architecture documentation.
- Troubleshooting guide.
- Hardware requirements.
- Known limitations.
- Changelog.
- Benchmark report.
- Security notes.
- Backup and restoration instructions.
- Release checklist.

Prepare the application for v0.1.0-alpha, but do not publish or push without approval.

## Mandatory constraints

- Entirely local AI inference.
- No paid APIs.
- No cloud inference.
- Qwen3:4B remains the default unless benchmarks justify an alternative.
- Support the existing 4 GB GPU.
- Preserve all existing core engines.
- Preserve all existing user data.
- Preserve the original Dream Economy.
- Avoid unnecessary dependencies.
- Avoid continuous GPU background workloads.
- Do not terminate unrelated user processes.
- Do not modify system-wide settings without approval.
- Do not push remotely.

## Execution workflow

First audit the existing implementation and establish baseline measurements.

Then create docs/polaris-spec.md containing this specification, the implementation plan and the packaging decision.

Implement in manageable phases, testing and committing each stable phase locally.

Where requirements conflict, prioritize data integrity, security, reliability, performance and then visual refinement.

Report blockers and trade-offs explicitly. Do not claim untested features work.

The finished experience should feel like a mysterious scientific instrument that discovers alternate realities, not an ordinary AI dashboard.

Product tagline:

ELSEWHERE — The internet of worlds that never existed.
