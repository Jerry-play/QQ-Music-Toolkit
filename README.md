# QQ Music Toolkit

QQ 音乐下载辅助工具 —— 提供 Windows 图形解密界面，同时保留加密文件解密、音频格式转换、元数据保留、空歌词清理、空文件夹清理、重复歌曲检测与清理等 CLI 功能。

---

## 功能特性

| 功能 | 命令 | 说明                                            |
|------|------|-------------------------------------------------|
| 歌曲列表 | `list` | 扫描并列出指定目录下的音频文件                  |
| 文件解密 | `decrypt` | 解密 QQ 音乐下载的加密文件（`.mflac` / `.mgg`） |
| 格式转换 | `convert` | 基于 ffmpeg 的音频格式转换，智能匹配编码参数    |
| 空歌词清理 | `clean-lrc` | 批量删除内容为"纯音乐提示"的空 `.lrc` 文件      |
| 空文件夹清理 | `clean-dirs` | 递归删除目录下所有空文件夹                      |
| 重复歌曲清理 | `dedup` | 基于文件名与元数据检测并删除相同的歌曲          |

---

### 外部工具

| 工具 | 用途 | 是否必须 |
|------|------|----------|
| [ffmpeg](https://ffmpeg.org/download.html) | 格式转换、音频信息探测 | 格式转换必须 |

> 确保 `ffmpeg` 和 `ffprobe` 已加入系统 `PATH` 环境变量。

### 运行环境

- **操作系统**：Windows（解密功能依赖 QQ 音乐桌面版进程）
- **QQ 音乐**：需提前启动并登录（解密时通过 Frida attach 到 `QQMusic.exe`）

---

## Windows 图形界面

Python 3.10 或更高版本可直接运行：

```powershell
python -m pip install -r requirements.txt
python gui_main.py
```

1. 点击“自动查找”扫描 QQ 音乐常见下载目录，或点击“选择文件…”手动选择一个或多个文件。加密的 `.mflac` / `.mgg` 会先解密；普通的 `.flac` / `.ogg` / `.mp3` / `.wav` / `.m4a` / `.aac` / `.opus` / `.wma` 可直接转换。
2. 点击“选择目录…”，选择处理后文件的保存位置。
3. 选择输出格式；默认为 MP3，也可选择 FLAC、M4A/AAC、WAV、AAC、Opus、OGG Vorbis、WMA 或保持原始格式。
4. 点击“开始处理”。只有处理 `.mflac` / `.mgg` 加密文件时才要求 QQ 音乐已启动并完全加载；普通 FLAC 等文件可直接转换。

自动查找只扫描用户音乐、下载目录及系统盘/程序所在盘上的 QQ 音乐常见目录，不会遍历整个磁盘；自定义下载位置仍可手动选择。界面和核心逻辑直接使用 Python/Windows 的 Unicode 路径，不通过 Shell 拼接参数，可处理中文和空格路径。转换为 MP3 或其他格式需要预先安装 ffmpeg 并将其加入 `PATH`。取消文件或目录选择不会清空之前的选择。若目标文件已存在，或多个源文件会生成同名目标，后续文件会被跳过，不会覆盖已有文件。

### 打包图形版 EXE

安装 PyInstaller 后，在项目根目录执行：

```powershell
python -m pip install pyinstaller
pyinstaller --noconfirm --clean --onefile --windowed --name QQMusicToolkit-GUI `
  --add-data "hook_qq_music.js;." `
  --add-binary "路径\\到\\ffmpeg.exe;." `
  --add-binary "路径\\到\\ffprobe.exe;." `
  --collect-all frida gui_main.py
```

生成的文件位于 `dist\QQMusicToolkit-GUI.exe`。打包时注意：

- 必须使用 Windows 环境，且 Python、Frida、QQ 音乐客户端的位数应匹配（通常都为 64 位）。
- `hook_qq_music.js` 不是 Python 模块，必须通过 `--add-data` 打入 EXE，否则运行时会提示脚本加载失败。
- 上述命令会把 `ffmpeg.exe` 和 `ffprobe.exe` 一并放入单文件 EXE，最终用户无需另行安装 ffmpeg；请把两个占位路径替换为本机实际路径。
- `--windowed` 会隐藏控制台；调试打包问题时可暂时去掉该参数查看底层错误。
- 如果打包日志提示找不到 `_frida`，可追加 `--hidden-import _frida`，并确认打包环境已安装 `requirements.txt` 中的 Frida 版本。
- GUI 未引入第三方界面库；`tkinter` 来自 Python 标准库，但某些精简 Python 发行版可能未包含 Tcl/Tk。

CLI 入口 `cli_main.py` 及原有命令保持不变。

---

## 快速开始
在本工具release页下载最新版工具exe文件后\
使用cmd切换工作目录至工具所在目录即可使用

```bash
# 查看帮助
qq-music-toolkit-v1.0.0.exe -h

# 列出默认下载目录的歌曲
qq-music-toolkit-v1.0.0.exe list
```

---

## 命令详解

### 1. `list` — 列出歌曲文件

```bash
# 列出默认下载目录（~/Music/VipSongsDownload）的歌曲
qq-music-toolkit-v1.0.0.exe list

# 列出指定目录
qq-music-toolkit-v1.0.0.exe list ./my_music

# 只列出 mp3 和 flac 文件
qq-music-toolkit-v1.0.0.exe list ./my_music -e mp3,flac
```

| 参数 | 说明 |
|------|------|
| `directory` | 扫描目录（可选，默认使用 QQ 音乐下载目录） |
| `-e, --extensions` | 扩展名筛选，逗号分隔 |

---

### 2. `decrypt` — 解密加密文件

解密 QQ 音乐下载的 `.mflac` / `.mgg` 加密文件。

```bash
# 解密到源文件所在目录（保持目录结构）
qq-music-toolkit-v1.0.0.exe decrypt -i ./encrypted

# 解密并删除原始加密文件（替换模式）
qq-music-toolkit-v1.0.0.exe decrypt -i ./encrypted --replace

# 解密到指定输出目录
qq-music-toolkit-v1.0.0.exe decrypt -i ./encrypted -o ./decrypted

# 解密并转换为 MP3 格式
qq-music-toolkit-v1.0.0.exe decrypt -i ./encrypted -o ./mp3 -f mp3

# 解密 + 转换 + 替换
qq-music-toolkit-v1.0.0.exe decrypt -i ./encrypted -o ./mp3 -f mp3 --replace
```

| 参数 | 说明 |
|------|------|
| `-i, --input` | 输入目录（包含 `.mflac`/`.mgg` 文件） |
| `-o, --output` | 输出目录（不指定则输出到源文件所在目录） |
| `-f, --format` | 输出格式：`mp3`, `flac`, `m4a`, `wav`, `aac`, `opus`, `ogg`, `wma` |
| `--replace` | 替换模式：解密成功后删除原始加密文件 |

> ⚠️ 使用 `--replace` 前请确保已备份重要文件。未指定 `-o` 时启用替换模式会要求二次确认。

---

### 3. `convert` — 格式转换

基于 ffmpeg 的智能格式转换，自动根据源文件品质选择最优编码参数。

```bash
# 转换单个文件
qq-music-toolkit-v1.0.0.exe convert -i song.flac -f mp3

# 批量转换（输出到各源文件所在目录）
qq-music-toolkit-v1.0.0.exe convert -i ./flac -f mp3

# 批量转换到指定目录（保持目录结构）
qq-music-toolkit-v1.0.0.exey convert -i ./flac -o ./mp3 -f mp3

# 转换后删除源文件
qq-music-toolkit-v1.0.0.exe convert -i song.flac -f mp3 --replace
```

| 参数 | 说明 |
|------|------|
| `-i, --input` | 输入文件或目录（必须） |
| `-o, --output` | 输出目录（不指定则输出到源文件所在目录） |
| `-f, --format` | 输出格式，默认 `mp3` |
| `--replace` | 转换成功后删除源文件 |

**支持的格式**：`mp3` / `flac` / `m4a` / `wav` / `aac` / `opus` / `ogg` / `wma`

**智能编码策略**：
- 无损源 → MP3：使用 VBR 高质量模式（~190-210kbps）
- OGG → MP3：采用保守码率策略，避免文件膨胀
- 有损源 → MP3：根据源码率自适应选择质量等级
- 无损 → FLAC：保持原始品质
- 自动保留源文件元数据（标题、艺术家、专辑等）

---

### 4. `clean-lrc` — 清理空歌词

删除内容为 `[00:00:00]此歌曲为没有填词的纯音乐，请您欣赏` 的 `.lrc` 文件。

```bash
# 扫描并删除（需手动确认）
qq-music-toolkit-v1.0.0.exe clean-lrc ./lyrics

# 自动确认，无需交互
qq-music-toolkit-v1.0.0.exe clean-lrc ./lyrics -y
```

| 参数 | 说明 |
|------|------|
| `directory` | 扫描目录 |
| `-y, --yes` | 自动确认 |

---

### 5. `clean-dirs` — 清理空文件夹

递归删除目录下所有空文件夹（自底向上扫描）。

```bash
# 扫描并删除（需手动确认）
qq-music-toolkit-v1.0.0.exe clean-dirs ./music

# 预览模式：只列出空文件夹，不实际删除
qq-music-toolkit-v1.0.0.exe clean-dirs ./music --dry-run

# 自动确认
qq-music-toolkit-v1.0.0.exe clean-dirs ./music -y
```

| 参数 | 说明 |
|------|------|
| `directory` | 扫描目录 |
| `-y, --yes` | 自动确认 |
| `--dry-run` | 预览模式 |

---

### 6. `dedup` — 删除重复歌曲

基于文件名称及元数据查找同目录的重复文件，支持二种模式：

```bash
# 手动模式：每组重复提示选择删除哪个
qq-music-toolkit-v1.0.0.exe dedup ./music

# 预览模式：只列出重复文件
qq-music-toolkit-v1.0.0.exe dedup ./music --dry-run

# 指定扫描的文件类型
qq-music-toolkit-v1.0.0.exe dedup ./music -e mp3,flac
```

| 参数 | 说明 |
|------|------|
| `directory` | 扫描目录 |
| `-e, --extensions` | 扩展名筛选，逗号分隔 |
| `--dry-run` | 预览模式 |
---

## 注意事项

1. **解密前请启动 QQ 音乐**：解密功能通过 Frida attach 到 `QQMusic.exe` 进程，需确保 QQ 音乐已运行。
2. **ffmpeg 需提前安装**：格式转换和指定输出格式的解密功能依赖 ffmpeg。
3. **替换模式请谨慎**：`--replace` 参数会在操作成功后删除源文件，建议先备份或使用 `--dry-run` 预览。
---

## 常见问题

**Q: 提示"未找到 QQMusic.exe 进程"**
A: 请先启动 QQ 音乐桌面版并等待其完全加载。

**Q: 提示"ffmpeg 未安装"**
A: 请从 [ffmpeg 官网](https://ffmpeg.org/download.html) 下载并将 `bin` 目录加入系统 PATH。

**Q: 解密后文件无法播放**
A: 请确认下载资源完整性和QQ音乐版本。若无法解决，请提交Issue并附上相关报错与版本信息。

---

## 致谢

本项目核心解密代码来自以下开源项目改进：

- [QQ-Music-Audio-Decryption-Tool](https://github.com/HanZeYu-momo/QQ-Music-Audio-Decryption-Tool) - 原始 Frida 解密方案与 JavaScript 脚本源代码

感谢`HanZeYu-momo`的贡献！

---

## License

GNU GENERAL PUBLIC LICENSE 
Version 3, 29 June 2007
