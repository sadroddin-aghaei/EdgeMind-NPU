# EdgeMind NPU

**Local AI Assistant with NPU/GPU/CPU Acceleration for Windows 11**

![Version](https://img.shields.io/badge/Version-1.1.0-blue)
![Python](https://img.shields.io/badge/Python-3.10+-green)
![License](https://img.shields.io/badge/License-SNCL-red)

> Run AI models such as Google Gemma and Qwen **locally and offline** on your Windows device.

> Powered by your hardware: **Intel NPU → GPU → CPU**

**Created and maintained by [Sadroddin Aghaei](https://github.com/sadroddin-aghaei).**

**Repository:** https://github.com/sadroddin-aghaei/EdgeMind-NPU

---

## 🆕 What's new in 1.1.0

* Completely redesigned interface with **Light, Dark and OLED** themes (plus "follow system"), Persian/English UI
  and a mirrored layout for Persian
* Markdown rendering, code blocks with syntax colours and a copy button, per-paragraph text direction
* Reliable **Stop** button, real token streaming for OpenVINO, and no more UI freezes while loading models or
  detecting hardware
* Long chats no longer fail: history is trimmed automatically to fit the model's context window
* OpenVINO models in the Model Manager so the **Intel NPU can actually be used**, with automatic NPU → GPU → CPU fallback
* Fixed model downloads (wrong repository / split files), resumable downloads with size verification
* Settings that were previously ignored now work (models folder, language, preferred device, system prompt)
* Update notifications, installer + portable ZIP releases built by GitHub Actions

---

## ✨ Features

* **🧠 NPU Acceleration** — Automatic detection and use of Intel Core Ultra NPU
* **🔒 Fully Offline** — AI inference can run locally without sending conversations to the cloud
* **💬 Modern Chat Interface** — Markdown, syntax-highlighted code blocks with copy button, per-paragraph RTL/LTR detection (Persian + English in the same answer)
* **📦 Model Manager** — Download and manage supported AI models directly from the application
* **⚡ Two Backends** — OpenVINO GenAI (Intel NPU → GPU → CPU) and llama.cpp (GGUF)
* **📄 File Analysis** — Upload and analyze PDFs, DOCX, images and text files
* **🎨 Light, Dark & OLED Themes** — follows the Windows setting or can be fixed; the OLED theme uses pure black
* **🔄 Update notifications** — checks GitHub Releases for a newer version (can be switched off)
* **💾 Persistent Storage** — Conversations stored locally using SQLite
* **📥 Import/Export** — Backup and restore conversations
* **🎯 Smart Backend Selection** — Automatically select the most appropriate available hardware backend

---

## 🤖 Supported Models

| Model                          | Format   |    Size | RAM Required | Runs on            |
| ------------------------------ | -------- | ------: | -----------: | ------------------ |
| Google Gemma 2 2B              | GGUF     | ~1.7 GB |         4 GB | CPU (GPU build)    |
| Google Gemma 3 4B              | GGUF     | ~2.5 GB |         6 GB | CPU (GPU build)    |
| Qwen 2.5 1.5B                  | GGUF     | ~1.1 GB |       2.5 GB | CPU (GPU build)    |
| Qwen 2.5 3B                    | GGUF     | ~2.1 GB |         4 GB | CPU (GPU build)    |
| Qwen 2.5 7B                    | GGUF     | ~4.7 GB |         8 GB | CPU (GPU build)    |
| Microsoft Phi-3.5 Mini         | GGUF     | ~2.4 GB |       4.5 GB | CPU (GPU build)    |
| Qwen 2.5 1.5B (OpenVINO)       | OpenVINO | ~1.0 GB |         3 GB | **NPU** / GPU / CPU |
| Qwen 2.5 7B (OpenVINO)         | OpenVINO | ~4.4 GB |        10 GB | **NPU** / GPU / CPU |

> The Intel NPU can only run **OpenVINO** models. GGUF models run through llama.cpp on the CPU (or GPU when
> llama-cpp-python was built with GPU support). If a model cannot be compiled for the NPU, EdgeMind automatically
> falls back to the GPU and then the CPU.

> Model availability and hardware acceleration depend on the model format, backend, drivers and supported hardware.

---

## 📋 System Requirements

| Component | Minimum           | Recommended              |
| --------- | ----------------- | ------------------------ |
| OS        | Windows 10 64-bit | Windows 11               |
| RAM       | 4 GB              | 16 GB+                   |
| CPU       | Any x64 processor | Intel Core Ultra         |
| GPU       | Integrated        | NVIDIA / AMD / Intel Arc |
| Storage   | 5 GB free         | 20 GB+ free              |
| Python    | 3.10+             | 3.11+                    |

For NPU acceleration, an **Intel Core Ultra processor with a supported Intel NPU and compatible drivers** is required.

---

# 🚀 Installation

## Prerequisites

### 1. Python

Install Python 3.10 or newer:

https://www.python.org/downloads/

During installation, enable:

```text
Add Python to PATH
```

### 2. Git

Git is optional but recommended:

https://git-scm.com/

### 3. Visual C++ Build Tools

Required for some `llama-cpp-python` configurations.

Download:

https://visualstudio.microsoft.com/visual-cpp-build-tools/

Select:

```text
Desktop development with C++
```

---

## Step 1 — Clone the Repository

```bash
git clone https://github.com/sadroddin-aghaei/EdgeMind-NPU.git
cd EdgeMind-NPU
```

Alternatively, download the repository as a ZIP file from GitHub.

---

## Step 2 — Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows:

```bash
venv\Scripts\activate
```

---

## Step 3 — Install Dependencies

### Basic installation

```bash
pip install -r requirements.txt
```

### Intel OpenVINO

For Intel NPU/GPU acceleration:

```bash
pip install openvino openvino-genai
```

> ONNX Runtime / DirectML is no longer part of the requirements: no engine used it.

---

## Step 4 — Verify Installation

```bash
python -c "import PySide6; print('PySide6:', PySide6.__version__)"
```

Check OpenVINO devices:

```bash
python -c "import openvino as ov; core=ov.Core(); print('Available devices:', core.available_devices)"
```

If the Intel NPU is supported and correctly configured, it should appear among the available OpenVINO devices.

---

## Step 5 — Run EdgeMind NPU

```bash
python main.py
```

---

# 📖 Usage Guide

## First Launch

1. Launch EdgeMind NPU.
2. The application detects available hardware.
3. Open **Model Manager**.
4. Select a supported model.
5. Download the model.
6. Load the model.
7. Start chatting.

---

## 💬 Chat Features

* Message input
* Streaming responses
* Markdown rendering
* Code blocks
* Code copying
* File attachments
* Drag & Drop
* Conversation history
* New conversations
* Conversation management
* Persian/RTL interface

---

## 📎 File Attachments

EdgeMind NPU is designed to support local analysis of:

* PDF
* DOCX
* TXT
* Images
* Other supported text-based files

Files are processed locally where supported by the selected model and backend.

---

## 🇮🇷 Persian / Farsi Support

EdgeMind NPU includes support for:

* Complete Persian and English interface (Settings → General → Language)
* Mirrored (right-to-left) layout when Persian is selected
* Text direction detected **per paragraph**, so mixed Persian / English answers and code look right
* Bundled [Vazirmatn](https://github.com/rastikerdar/vazirmatn) font (SIL Open Font License)
* Persian and multilingual models

---

# ⚙️ AI Configuration

Available AI settings may include:

| Parameter      | Default | Description                  |
| -------------- | ------: | ---------------------------- |
| Temperature    |    0.70 | Controls response randomness |
| Top P          |    0.90 | Nucleus sampling             |
| Top K          |      40 | Limits token selection       |
| Max Tokens     |    2048 | Maximum response length      |
| Repeat Penalty |     1.1 | Reduces repetitive output    |
| Context Length |    4096 | Context window               |
| GPU Layers     |    Auto | GPU offloading configuration |

---

# 🧠 Hardware Acceleration

EdgeMind NPU is designed around automatic hardware selection.

Preferred execution order:

```text
Intel NPU
   ↓
GPU
   ↓
CPU
```

### Intel Core Ultra NPU

OpenVINO is used for supported Intel hardware acceleration.

Check available devices:

```python
import openvino as ov

core = ov.Core()

print("Available devices:")

for device in core.available_devices:
    print(device)
    print(core.get_property(device, "FULL_DEVICE_NAME"))
```

### NVIDIA GPU

For compatible NVIDIA configurations, GPU acceleration can be provided through supported llama.cpp/CUDA configurations.

### AMD / Intel GPU

Compatible GPU acceleration may be available through supported Vulkan/OpenVINO configurations.

### DirectML

For supported hardware:

```bash
pip install onnxruntime-directml
```

---

# 🏗️ Building for Windows

## Local build (PyInstaller)

```bash
pip install -r requirements-dev.txt
pyinstaller build.spec --noconfirm
```

The application folder is created in `dist\EdgeMindNPU\` (run `EdgeMindNPU.exe`). To also build the installer,
install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and run:

```bash
iscc /DAppVersion=1.1.0 installer\EdgeMindNPU.iss
```

## Windows architecture

Releases are built for **64-bit Windows (x64 / x86-64, Intel and AMD)**. A 32-bit (x86) build is not possible with
the current stack: Qt 6 / PySide6, OpenVINO and llama-cpp-python do not ship 32-bit Windows builds, and a 32-bit
process is limited to 2-4 GB of memory, which is too little for language models. The Intel NPU is also only present
in 64-bit CPUs.

## Publishing a release

1. Change `APP_VERSION` in `src/config.py` (and the version badge above).
2. Run the tests: `python -m pytest`.
3. Commit, then create and push a tag that matches the version:

   ```bash
   git add -A
   git commit -m "Release v1.1.0"
   git tag v1.1.0
   git push origin main --tags
   ```

4. The **Release** workflow (`.github/workflows/release.yml`) runs the tests, builds the app, smoke-tests it,
   creates `EdgeMindNPU-<version>-win-x64-setup.exe`, a portable `.zip` and `SHA256SUMS.txt`, and publishes them on
   the repository's **Releases** page. Running the workflow manually ("Run workflow") builds the same files as
   downloadable artifacts without publishing.

Installed copies check the latest GitHub Release at startup and show an *update available* banner (Settings →
General → "Check for updates on startup" turns this off). The check only reads public release information.

---

# 📁 Project Structure

```text
EdgeMind-NPU/
│
├── main.py
├── build.spec
├── requirements.txt
├── requirements-dev.txt
├── README.md
├── LICENSE
│
├── .github/workflows/        # ci.yml, release.yml
├── installer/                # Inno Setup script
├── assets/fonts/             # Vazirmatn (OFL)
├── tests/
│
├── src/
│   ├── __init__.py
│   ├── config.py
│   │
│   ├── utils/
│   │   ├── hardware.py
│   │   ├── settings.py
│   │   ├── updater.py
│   │   └── file_processor.py
│   │
│   ├── database/
│   │   ├── models.py
│   │   └── db_manager.py
│   │
│   ├── ai_engine/
│   │   ├── base.py
│   │   ├── llama_engine.py
│   │   ├── openvino_engine.py
│   │   └── engine_manager.py
│   │
│   ├── model_manager/
│   │   ├── manager.py
│   │   └── downloader.py
│   │
│   └── ui/
│       ├── styles.py         # Light / Dark / OLED themes
│       ├── icons.py
│       ├── i18n.py           # Persian / English strings
│       ├── dialogs.py
│       ├── main_window.py
│       │
│       ├── widgets/
│       │   ├── chat_bubble.py
│       │   ├── message_input.py
│       │   ├── chat_area.py
│       │   ├── sidebar.py
│       │   ├── toast.py
│       │   └── resource_monitor.py
│       │
│       └── windows/
│           ├── settings_window.py
│           └── model_manager_window.py
│
├── icons/
└── models/
```

---

# 🔒 Privacy

EdgeMind NPU is designed with a **local-first and privacy-focused architecture**.

The goal is to allow supported AI models to run directly on the user's device without requiring cloud inference.

Network access may still be required for:

* Downloading models
* Installing dependencies
* Checking GitHub for a new version (optional, can be disabled in Settings)
* Other explicitly requested online features

---

# 🛠️ Troubleshooting

## `No module named 'PySide6'`

```bash
pip install PySide6
```

## OpenVINO NPU is not detected

Check:

1. Your processor supports an Intel NPU.
2. Intel NPU drivers are installed and up to date.
3. OpenVINO is installed correctly.
4. Your model/backend supports NPU execution.

Check detected devices:

```bash
python -c "import openvino as ov; print(ov.Core().available_devices)"
```

## Application crashes on startup

Run from a terminal:

```bash
python main.py
```

Check the resulting error message and application logs.

---

# 📝 License

## Sadroddin Non-Commercial License (SNCL) v1.0

Copyright © 2026 **Sadroddin Aghaei**.

EdgeMind NPU is proprietary software released under the **Sadroddin Non-Commercial License (SNCL)**.

The source code may be viewed, studied, modified, and used for **personal, educational, research, testing, and other non-commercial purposes**, subject to the terms of the license.

The following activities require prior written permission from **Sadroddin Aghaei**:

* Commercial use
* Commercial redistribution
* Commercial distribution
* Commercial derivative works
* SaaS or hosted deployment for commercial purposes
* Incorporating EdgeMind NPU into a commercial product or service
* Selling or licensing EdgeMind NPU or derivative works commercially

The complete terms and conditions are available in the [`LICENSE`](LICENSE) file.

**Copyright © 2026 Sadroddin Aghaei. All rights reserved.**

> The EdgeMind NPU source code is publicly available for transparency and development purposes. Public availability of the source code does not grant permission for prohibited commercial use.

---

# 🙏 Credits

EdgeMind NPU is built using and/or designed to work with technologies including:

* **OpenVINO** — Intel hardware acceleration
* **llama.cpp** — Local model inference
* **PySide6** — Qt for Python
* **ONNX Runtime** — Model inference and hardware acceleration
* **Hugging Face** — Model hosting ecosystem
* **Google** — Gemma model family
* **Alibaba Cloud** — Qwen model family

All third-party software, models, model weights, and other components remain subject to their respective licenses and terms.

---

# 👨‍💻 Author

**Sadroddin Aghaei**

GitHub:
https://github.com/sadroddin-aghaei

Project:
https://github.com/sadroddin-aghaei/EdgeMind-NPU

---

<p align="center">

**Built with ❤️ by Sadroddin Aghaei**

</p>
