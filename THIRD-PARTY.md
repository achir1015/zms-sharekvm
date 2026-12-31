# 第三方元件 Third-party components

本專案自己的程式碼以 [MIT](LICENSE) 授權。Windows 安裝檔另外包含下列元件，內容未修改。
The project's own code is MIT licensed. The Windows installer also contains these unmodified components.

| Component | License |
| --- | --- |
| Python 3.12 (includes OpenSSL 3 and libffi) | PSF-2.0; Apache-2.0 (OpenSSL); MIT (libffi) |
| MariaDB Server 10.11.18, official Windows build, run as a separate process | GPL-2.0 (`mariadb\COPYING`, `mariadb\THIRDPARTY`); [source code](https://archive.mariadb.org/mariadb-10.11.18/source/) |
| pywebview | BSD-3-Clause |
| Microsoft Edge WebView2 SDK libraries (shipped with pywebview) | BSD-3-Clause style, Microsoft |
| pythonnet, clr_loader | MIT |
| cffi / pycparser | MIT-0 / BSD-3-Clause |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| Pillow | MIT-CMU |
| PyMySQL, bottle, proxy_tools | MIT |
| certifi | MPL-2.0 |
| typing_extensions | PSF-2.0 |
| setuptools, packaging | MIT; Apache-2.0 OR BSD-2-Clause |
| PyInstaller bootloader | GPL-2.0-or-later with an exception that allows any license for the packaged program |
| Inno Setup runtime | Inno Setup License |
| Microsoft Visual C++ runtime | Microsoft redistributable (system library) |

Noto Sans TC (`tools/fonts`, SIL OFL 1.1) is used only to draw the icons and is not in the installer.

## 教學語音 Tutorial voice recordings

`assets/voice/*.mp3` 是用 IndexTTS 產生的語音，不是程式碼，也**不適用 MIT 授權**。IndexTTS 採用 [bilibili Model Use License Agreement](https://github.com/index-tts/index-tts/blob/main/LICENSE)，不是 OSI 認可的開源授權。安裝檔不含模型本身。

The recordings in `assets/voice/*.mp3` were generated with IndexTTS. They are audio data, not code, and are **not covered by the MIT license**. IndexTTS is published under the [bilibili Model Use License Agreement](https://github.com/index-tts/index-tts/blob/main/LICENSE), which is not an OSI-approved license. The model itself is not included. As that agreement requires:

> Any modifications made to the original model in this Derivative Work are not endorsed, warranted, or guaranteed by the original right-holder of the original model, and the original right-holder disclaims all liability related to this Derivative Work.
