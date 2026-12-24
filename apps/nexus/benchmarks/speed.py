"""How fast each model runs at each context size and GPU share.

uv run python -m benchmarks.speed
"""
from benchmarks.probe import Peak, chat, save, unload

# model, context, layers on the GPU (None lets Ollama decide)
CASES = [
    ("qwen3:4b", 8192, None), ("qwen3:4b", 4096, None), ("qwen3:4b", 4096, 99), ("qwen3:4b", 3072, 99),
    ("mistral:7b-instruct", 8192, None), ("mistral:7b-instruct", 4096, None), ("mistral:7b-instruct", 4096, 24),
    ("llama3.2:latest", 8192, None), ("llama3.2:latest", 4096, None), ("llama3.2:latest", 4096, 99),
]
PROMPT = "\n".join(f"Record {n}: vial {n * 37 % 991} was deposited on night {n} by a sleeper in room {n % 40}."
                   for n in range(60)) + "\n\nTell a long, detailed story about these deposits."

if __name__ == "__main__":
    rows = []
    for model, context, layers in CASES:
        unload()
        options = {"num_ctx": context, "num_predict": 120, "seed": 1, **({"num_gpu": layers} if layers else {})}
        with Peak() as watch:
            cold = chat(model, "You are a novelist.", PROMPT, **options)
            warm = cold if "error" in cold else chat(model, "You are a historian.", PROMPT, **options)
        row = {"model": model, "context": context, "gpu_layers": layers or "auto", "cold_s": cold["seconds"],
               **{k: v for k, v in warm.items() if k != "text"}, **watch.peak}
        rows.append(row)
        print(row, flush=True)
        save("speed", rows)
    unload()
