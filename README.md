# Voxora Pot

把本地文件中的语音翻译成字幕，在每条字幕生成后向 PotPlayer 的外部语音引擎接口输出时间戳和译文。识别、翻译和 SRT 写入由 [Voxora Core](https://github.com/nikumatane/voxora-core) 提供，权重保存在本机。

**当前是外部引擎协议原型。** Windows 播放器实机接入尚待验证。已支持直接从命令行处理本地文件，包含 PotPlayer 导出的整段临时音频。直播和系统声音采集属于 [Voxora Live](https://github.com/nikumatane/voxora-live) 的范围。

## 安装与模型设置

将最新的 `voxora-core` 和 `voxora-pot` 两个仓库放在同一父目录。使用包含 Tcl/Tk 的 Python 3.12，在 `voxora-pot` 目录中用 Windows PowerShell 安装。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '../voxora-core[inference]' -e .
.\Voxora-Pot-Settings.cmd
```

安装后可直接双击 **Voxora-Pot-Settings.cmd** 打开独立模型窗口，也可在已激活的环境中运行 `voxora-pot-settings`。旧版源码升级后需重新执行安装命令以注册入口。

1. 选择 Whisper Base（轻量，首次约 1.50 GB）或 Whisper Small（默认，首次约 1.83 GB）。两者均包含共享的 Hy-MT3 1.8B Q4_K_M 翻译模型。窗口显示还需下载的大小。
2. 选择 Hugging Face 或 ModelScope，点击「下载并启用」。文件齐全时可直接「校验并启用」。校验通过后才保存，下一次生成字幕时生效。
3. 下载过程中关闭窗口会请求取消，当前网络读写可能需要等到返回或超时。已完成的文件可复用。进入最后的校验和保存阶段后，窗口会等待它完成再关闭。

Windows 默认位置为 `%LOCALAPPDATA%\Voxora\models`。Live 和 Pot 可共用下载文件，分别记住选择。自定义目录时，让设置窗口和播放器使用同一 `VOXORA_MODELS` 环境变量。模型设置工具独立于播放器，生成字幕时缺少模型会直接报错，播放过程不会启动下载或弹出设置窗口。

## 在命令行试用

```powershell
.\.venv\Scripts\voxora-pot.exe 'D:\Movies\sample.mkv' --source en --target zh
```

终端显示的字幕带时间戳。播放器通过管道接收原始字节，测试时不要用会重新编码的 PowerShell 管道转发。

**提前生成**。播放前用 Pot 当前选定的模型生成字幕，手动加载到播放器或使用播放器的同名字幕选项。省略 `--bilingual` 可以只保留译文。

```powershell
.\.venv\Scripts\voxora-pot.exe 'D:\Movies\sample.mkv' --output_dir 'D:\Movies' --source en --target zh --bilingual
```

**边处理边返回**。下面的调用模拟播放器参数。输出目录须已存在，且不能有同名字幕。每条字幕生成后立即刷新标准输出，处理结束后应能读取 `D:\Output\sample.srt`。

```powershell
.\.venv\Scripts\voxora-pot.exe 'D:\Movies\sample.mkv' --model small --model_dir 'D:\Models' --output_dir 'D:\Output' --compute_type float16 --language English --beep_off --output_format srt
```

| 输入或选项 | 行为 |
| --- | --- |
| 第一个位置参数 | 可读取的本地文件路径。临时音频可用 `.tmp` 扩展名 |
| `--language` | 原语言代码或 English、Japanese、Korean、Chinese。目标语言默认中文 |
| `--asr`、`--mt` | 路径优先级依次为命令行参数、`VOXORA_ASR` 与 `VOXORA_MT` 环境变量、Pot 设置窗口选择。识别和翻译路径可分别覆盖 |
| `--model`、`--model_dir`、`--compute_type`、`--beep_off` | 接受播放器原引擎参数，模型与运行设备由 Core 单独配置 |
| `--output_dir` | 额外写入与输入文件同名的 `.srt`，已有文件受保护。省略时只输出协议行 |
| `--bilingual` | 在管道的一行内用 ` / ` 分隔原文和译文，SRT 按 Core 的双语格式保存 |

## 协议及取舍

外部引擎有机会将字幕逐条交给播放器，沿用原生字幕样式和时间轴。反复重新加载 SRT 需要额外控制播放器，还需处理播放位置和显示中断。当前只输出协议行和可选的 SRT 文件。

- 标准输出使用 UTF-8。首条字幕之前输出一次 BOM 与 CRLF，随后每条记录以 CRLF 结束。未识别出语音时不写协议行。诊断信息走标准错误。
- 首小时内的时间戳使用 `MM:SS.mmm`，达到一小时后使用 `HH:MM:SS.mmm`。
- 协议依据为社区实现的[格式化函数](https://github.com/Deemos98/potplayer_whisper_fusion/blob/main/potplayer_whisper_fusion.py)、[外部进程输出](https://github.com/Deemos98/potplayer_whisper_fusion/blob/main/brige3.py)和 [CrispASR 的命令行观察](https://github.com/DravenH/crispasr-potplayer)。不同版本或引擎入口可能只读取最终 SRT，尚无官方兼容保证。

```text
[00:01.250 --> 00:03.800] 你好。
[59:59.999 --> 01:00:01.050] 下一句。
```

## Windows 打包与接入验证

在测试目录中分别构建外部引擎和模型设置程序。以下是待 Windows 实机验证的 PyInstaller 构建起点。

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --onedir --console --name faster-whisper-xxl --paths src --collect-all faster_whisper --collect-all ctranslate2 --collect-all llama_cpp src\voxora_pot\__main__.py
.\.venv\Scripts\python.exe -m PyInstaller --onedir --windowed --name Voxora-Pot-Settings --paths src src\voxora_pot\settings.py
```

1. 双击 `dist\Voxora-Pot-Settings\Voxora-Pot-Settings.exe` 完成模型设置。用 `dist\faster-whisper-xxl\faster-whisper-xxl.exe` 执行上面的模拟命令。检查时间戳、中文和 SRT，排除打包依赖或模型路径问题。
2. 只在隔离的 PotPlayer 测试副本上验证。若版本支持自定义外部可执行文件，指向打包程序。固定路径版本可在测试副本的空 `Engine\Faster-Whisper-XXL\` 目录放入打包目录内的全部内容，保留 `_internal`。不要覆盖日常播放器的引擎文件。
3. 以同一用户身份启动测试播放器。打开一段有多句对话、没有现成字幕的视频。在「声音生成字幕」中选择 Faster-Whisper-XXL。记录版本、第一句何时出现、进程是否仍在运行，再检查暂停、跳转和最终字幕时间轴。
4. 如果只有进程结束后才出现字幕，记录为仅最终 SRT 可用。独立的「声音生成字幕（实时）」在某些版本中通过进程内 DLL 实现，不属于本适配器支持的外部引擎入口。验证完成后关闭测试副本即可。

当前顺序处理整个输入文件。播放器何时交出音频、是否逐句显示由版本和入口决定。未实现按播放位置抢先转写、自动缓存或直播流接入。

## 开发测试

安装 Core 与本项目后运行 `python -m unittest discover -s tests -v`。测试包括模型选择优先级、模拟下载进度及取消、失败保留旧选择、协议输出与 SRT 写入，无需联网、模型或 PotPlayer。macOS 可用 `python -m voxora_pot.settings` 单独检查设置窗口。
