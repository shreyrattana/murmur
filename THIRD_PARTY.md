# Other people's work in Murmur

Murmur's own code is under the [MIT License](LICENSE). It relies on the projects below, each under its own license.

## Included in this repository (`web/vendor`)
- **three.js** r170, with OrbitControls and CSS2DRenderer. MIT License, Copyright © 2010-2024 three.js authors. https://github.com/mrdoob/three.js
- **KaTeX** 0.16.11, with its fonts. MIT License, Copyright © 2013-2020 Khan Academy and other contributors. https://github.com/KaTeX/KaTeX

Both use the same MIT License text:

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Downloaded by the installer
The full list is in [requirements.txt](requirements.txt). The main ones:
- PySide6 (Qt for Python): LGPL-3.0
- faster-whisper, CTranslate2, ONNX Runtime, keyboard, mss: MIT
- Anthropic SDK, requests, uiautomation: Apache-2.0
- NumPy, SymPy, psutil: BSD
- kokoro-onnx: MIT. It uses phonemizer and eSpeak NG, which are GPL-3.0
- On PCs with an NVIDIA card, if you say yes: NVIDIA's cuBLAS, cuDNN and NVRTC, under NVIDIA's own license

## Downloaded when you choose them
- Whisper speech models, by OpenAI: MIT
- Kokoro-82M voice: Apache-2.0
- Qwen2.5 7B, Qwen3 8B and Qwen3.5 9B: Apache-2.0
- Qwen2.5 3B (the Light model): Qwen Research License, for non-commercial use only
- Ollama is a separate app that you install yourself: MIT
