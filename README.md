# Pipetting Twin

AG2-powered lab automation demo with a Rust/WASM pipetting simulator, FastAPI backend, OpenTelemetry traces, and browser-visible run history.

## Run

```bash
cp .env.example .env
# Add OPENAI_API_KEY to .env
# Add TAVILY_API_KEY to enable evidence-backed protocol search
./run_demo.sh
```

Then open:

- UI: `http://127.0.0.1:8080/`
- Backend status: `http://127.0.0.1:8001/status`
- Run records: `http://127.0.0.1:8001/runs`

## Notes

- `.env`, `.venv`, run records, and Rust build output are ignored.
- The small generated WASM web bundle is committed so the demo can run even if `wasm-pack` is unavailable.
- Set `OTEL_EXPORTER_OTLP_ENDPOINT` in `.env` to also export traces to an OTLP-compatible backend.
- Use **Research Real Protocol** in the UI to search approved protocol sources, generate a real 12-well deck, and animate the generated transfer plan.
