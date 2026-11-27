# DieHard HLS Studio — cloud deployment

## Local development

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

The UI is a separate Streamlit layer. The original HLS engine modules and CLI remain the source of truth.

## Docker (recommended for full toolchain)

```bash
docker build -t diehard-hls-studio .
docker run --rm -p 8501:8501 diehard-hls-studio
```

Open `http://localhost:8501`.

The image installs Graphviz, Icarus Verilog and Yosys. GTKWave is a desktop waveform viewer and is not required by the web server.

## Render deployment

1. Push this repository to GitHub.
2. In Render, create a new **Blueprint** and select the repository.
3. Render reads `render.yaml` and builds the Docker image.
4. Open the generated `https://...onrender.com` URL.

For public deployment, add authentication before exposing this engineering tool to untrusted users. The current application is a single-user project workspace; it does not yet provide per-user isolation, persistent cloud object storage, job queues, or access control. Ephemeral cloud filesystems may reset after redeploy/restart, so download important outputs or add persistent storage before relying on hosted artifacts.

## Cloud execution notes

- HLS compilation invokes the repository's original `main.py` in the service container.
- DSE invokes the existing `dse.py` matrix and requires Icarus Verilog and Yosys.
- Graph rendering requires Graphviz.
- Do not deploy with `--privileged`; the app does not need it.
