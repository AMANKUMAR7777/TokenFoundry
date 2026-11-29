# TokenFoundry

TokenFoundry is a native Windows desktop workspace for coding with local language models.
It uses Qt Widgets for the interface and Ollama for CPU and GPU inference.

![TokenFoundry desktop with a local coding session and model metrics](docs/desktop.png)

## Get started

1. Install and start [Ollama for Windows](https://ollama.com/download/windows).
2. Download the latest Windows ZIP from [GitHub Releases](https://github.com/AMANKUMAR7777/TokenFoundry/releases), extract it, and open **TokenFoundry.exe**. Keep the files in the extracted folder together.
3. Select an installed model or choose **Model library** to download one. Ask a question and press **Ctrl+Enter**.

For a source install, use Python 3.11 or later.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m tokenfoundry
```

## Coding workspace

- Open a project folder and select up to eight UTF-8 files to attach. TokenFoundry reads the selected files when sending the message. The Fast profile has room for short snippets. Use a larger context for longer files.
- Choose **Edit a file** to propose a replacement for a small source file. Review the diff and select **Apply to file** to write it. If the file changed on disk after generation, generate a fresh proposal.
- Start a new session with **Ctrl+N**. Sessions, settings, and recent throughput measurements are stored in a local workspace file.
- Open **Runtime** for token generation speed, time to first text, model load time, quantization, and estimated GPU placement. **Run benchmark** runs a repeatable 128-token generation workload with the active model and context.
- Press **Esc** or choose **Stop** to cancel a request. A partial chat reply stays in the session.
- Closing TokenFoundry asks Ollama to unload the models used in that app session and release their GPU memory.

The desktop app connects to Ollama on `127.0.0.1:11434`. Installed local models work offline. A model download requires network access through Ollama. Model output is shown as text and Markdown. File changes require a review and an explicit apply action.

## Model sizes and speed

The library offers these lower-memory variants. Disk sizes are approximate and exclude context and runtime overhead.

| Model | Parameters | Variant | Download |
| --- | ---: | --- | ---: |
| [Qwen 3](https://ollama.com/library/qwen3:4b-instruct) | 4B | Q4_K_M | 2.5 GB |
| [Llama 3.1](https://ollama.com/library/llama3.1:8b-instruct-q2_K) | 8B | Q2_K | 3.2 GB |
| [Gemma 2](https://ollama.com/library/gemma2:9b-instruct-q2_K) | 9B | Q2_K | 3.8 GB |
| [Qwen 2.5 Coder](https://ollama.com/library/qwen2.5-coder:14b-instruct-q2_K) | 14B | Q2_K | 5.8 GB |

The Fast profile sets a 2,048-token context and keeps the model loaded for five minutes by default. Smaller quantizations trade some output quality for lower memory use. Larger models may spill into system RAM and generate more slowly. For example, the 14B preset's weights alone exceed a 4 GB GPU's memory. Compare throughput after the first run to see how the same model performs when already loaded.

Measured on a GTX 1650 (4 GB) and Core i5-4570 with 12 GB RAM using the
128-token benchmark and the Fast profile. Token rates exclude load time.

| Model | Generation speed | GPU placement |
| --- | ---: | ---: |
| Qwen 3 4B | 15.1 tok/s | 72% |
| Llama 3.1 8B | 18.1 tok/s | 92% |
| Gemma 2 9B | 6.8 tok/s | 62% |
| Qwen 2.5 Coder 14B | 3.05 tok/s | 52% |

The model files on this PC were on a USB drive. Cold loads took 147 seconds
for Llama 3.1, 223 seconds for Gemma 2, and 520 seconds for Qwen 2.5 Coder.
Use the keep-loaded setting to reduce repeated load times when working with
one model.

Other local Ollama models appear in the model picker after installation. The library accepts custom local Ollama tags. For local GGUF files, use [Ollama's Modelfile import](https://docs.ollama.com/import) and select the resulting installed model.

## Build a Windows ZIP

From a source install, install the build dependency and run the packaging script.

```powershell
.\.venv\Scripts\python.exe -m pip install "pyinstaller>=6.11,<7"
.\build-windows.ps1
```

The application uses PySide6 and Qt under their open-source terms. See [third-party notices](THIRD_PARTY_NOTICES.md) for the Windows bundle and rebuilding with modified libraries. TokenFoundry source code uses the [MIT license](LICENSE).
