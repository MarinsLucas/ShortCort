# Componentes de terceiros

O Cortes Verticais distribui (no pacote do Windows) ou usa os componentes abaixo.

| Componente | Licença | Onde obter o código-fonte |
|---|---|---|
| **FFmpeg** (`bin/ffmpeg.exe`, `bin/ffprobe.exe`), build GPL de [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds) com libx264, libass e outros | GPL v3 (ver `bin/LICENSE.txt`) | https://ffmpeg.org/download.html e https://github.com/FFmpeg-Builds/FFmpeg-Builds |
| **Qt 6 / PySide6** | LGPL v3 | https://code.qt.io e https://download.qt.io/official_releases/QtForPython/ |
| **faster-whisper** e **CTranslate2** | MIT | https://github.com/SYSTRAN/faster-whisper · https://github.com/OpenNMT/CTranslate2 |
| **Modelos Whisper** (baixados no primeiro uso) | MIT | https://github.com/openai/whisper |
| **ONNX Runtime** | MIT | https://github.com/microsoft/onnxruntime |
| **NumPy** | BSD | https://github.com/numpy/numpy |
| **Fonte Roboto** (`shorts_app/assets/fonts`) | Apache 2.0 (ver `shorts_app/assets/LICENSE-Roboto.txt`) | https://github.com/googlefonts/roboto |

O FFmpeg é executado como programa separado; seu código-fonte correspondente
está disponível nos endereços acima.
