
# CondenserExpander — PySide Outliner

A small PySide-based outliner with three synchronized panes:
- center: the main / canonical outline (mid-level)
- left: a condensed view of the center (about 75% length)
- right: an expanded view of the center (about 125% length)

Use this app to quickly condense or expand outline nodes for brainstorming, note-taking, or preparing drafts.

**Key Idea**: the center pane is the source of truth. The left and right panes are automated transformations of the center content using an LLM provider (local or remote). The transform ratios are adjustable via configuration (defaults: condense 0.75, expand 1.25).

**Features**
- **Three-pane synchronized outliner**: edit the center and quickly see condensed / expanded variants.
- **Configurable LLM provider**: use `lmstudio` or `ollama` (local or network endpoints supported).
- **Adjustable ratios**: set condensation and expansion multipliers in the config.
- **Keyboard-friendly**: quick keys for condense/expand, copy, and sync.

**Quick Start**

- Requirements: Python 3.10+ and a local/machine-accessible LLM backend if you want automated condense/expand.
- Recommended packages: `PySide6`, `PyYAML`, and an HTTP client like `httpx` (or `requests`).

Example setup (recommended):

```bash
python -m venv .venv
source .venv/Scripts/activate   # on Windows (bash shell)
pip install PySide6 PyYAML httpx
```

Create a `config.yaml` next to `app.py` (example below), then run:

```bash
python app.py
```

**Configuration**

Place a `config.yaml` in the project root (or point the app at one). The app supports two provider styles: `lmstudio` and `ollama`. The minimal options are shown here:

```yaml
# config.yaml
provider: lmstudio           # or: ollama

# For lmstudio-style providers (HTTP endpoint)
lmstudio:
	endpoint: "http://localhost:8080"   # example endpoint
	model: "your-model-name"
	api_key: null                         # optional

# For Ollama (local server)
ollama:
	endpoint: "http://localhost:11434"  # default ollama server
	model: "llama2"                      # example model

# Transformation ratios applied to center text
condense_ratio: 0.75   # left pane ~= 75% of center
expand_ratio: 1.25     # right pane ~= 125% of center

# Optional network / request settings
timeout_seconds: 30
max_tokens: 1024
```

Notes:
- If `provider` is `lmstudio`, the app will use the `lmstudio` section. If `provider` is `ollama`, it will use the `ollama` section.
- You may supply `api_key` for providers that require auth. For local Ollama it is usually not needed.

**How it Works**

- When you edit or create an outline node in the center pane, the app sends the node’s text to the configured provider with a prompt instructing it to produce either a condensed or expanded version.
- The app multiplies the center content length by `condense_ratio` or `expand_ratio` to guide the LLM response. (The LLM may not produce exactly the length, but the prompt nudges it.)
- Transform requests are debounced and run asynchronously so the UI remains responsive.

**Sample prompts (internal)**
- Condense prompt: "Condense this text to about 75% of the original length while preserving key points and structure."
- Expand prompt: "Expand this text to about 125% of the original length, adding clarifying detail and examples while keeping the original meaning."

**Usage & Shortcuts**
- **Edit center**: type directly in the middle pane — changes automatically queue transforms.
- **Force condense**: `Ctrl+Alt+C` (example binding) — immediately send a condense request for selected node.
- **Force expand**: `Ctrl+Alt+E` — immediately send an expand request for selected node.
- **Copy pane**: `Ctrl+C` when a pane is focused.
- **Sync**: small sync button (or `Ctrl+S`) to push center -> left/right and optionally commit changes.

Customize shortcuts in the code or add a simple preferences UI as needed.

**Provider Integration Tips**
- lmstudio: ensure the endpoint is reachable and uses the expected API schema of your local LM server. Many lmstudio setups expose an HTTP JSON API.
- Ollama: default server at `http://localhost:11434` responds to model completions. Confirm the model name and server status before using.

If you want to run the app without a provider (offline mode), you can stub the API client to return heuristic shorten/lengthen results (basic approach: remove filler sentences for condense; add clarifying phrases for expand).

**Development**
- Code entrypoint: `app.py` (run with `python app.py`).
- UI framework: `PySide6`.
- Suggested dev tools: a linter (ruff/flake8) and a formatter (black) if you add more modules.

**Troubleshooting**
- No response from provider: check `config.yaml` endpoints and logs; confirm server is running.
- Too long/short results: tweak `condense_ratio` / `expand_ratio`, or adjust prompt templates in the code.
- Slow UI: reduce request frequency or increase debounce interval in the UI layer.

**Extending**
- Add provider adapters: each provider should implement a small interface: `send_prompt(text, prompt_type, settings)` returning transformed text.
- Add per-node metadata: allow per-node ratio overrides, tags, or custom prompts.

**Example `config.yaml` (both providers)**

```yaml
provider: ollama

lmstudio:
	endpoint: "http://localhost:8080"
	model: "starcoder-mini"
	api_key: null

ollama:
	endpoint: "http://localhost:11434"
	model: "llama2"

condense_ratio: 0.75
expand_ratio: 1.25
```

**License**
- MIT — modify as needed for your project.

---

If you want, I can also:
- add a small `requirements.txt` and `config.example.yaml`, or
- implement a minimal provider adapter for `ollama` so the app can run out of the box.

