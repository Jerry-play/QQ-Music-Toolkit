# QQ Music Toolkit

QQ 音乐下载辅助工具 —— 集成加密文件解密、音频格式转换、元数据保留、空歌词清理、空文件夹清理、重复歌曲检测与清理等功能的一站式 CLI 工具。

---

## 前置说明

本项目在release中提供了python的exe打包版本，可选择直接下载该版本后直接使用
```
toolkit_cli.exe
```
替换下文中所有
```
python cli_main.py
```
但是建议
```bash
git clone https://github.com/Jerry-play/QQ-Music-Toolkit.git
```
克隆仓库源代码到本地后使用

---

## 功能特性

| 功能 | 命令 | 说明 |
|------|------|------|
| 歌曲列表 | `list` | 扫描并列出指定目录下的音频文件 |
| 文件解密 | `decrypt` | 解密 QQ 音乐下载的加密文件（`.mflac` / `.mgg`） |
| 格式转换 | `convert` | 基于 ffmpeg 的音频格式转换，智能匹配编码参数 |
| 空歌词清理 | `clean-lrc` | 批量删除内容为"纯音乐提示"的空 `.lrc` 文件 |
| 空文件夹清理 | `clean-dirs` | 递归删除目录下所有空文件夹 |
| 重复歌曲清理 | `dedup` | 基于 MD5 哈希检测并删除内容完全相同的重复文件 |

---

## 项目结构

```
project/
├── cli_main.py              # CLI 入口（参数解析与命令分发）
├── hook_qq_music.js         # Frida Hook 脚本（解密核心）
├── README.md
└── func/
    ├── __init__.py          # 包初始化与公共导出
    ├── config.py            # 全局常量与默认配置
    ├── utils.py             # 通用工具（ffmpeg 检测、文件哈希、目录辅助）
    ├── scanner.py           # 文件扫描 / 歌曲列表
    ├── metadata.py          # 元数据提取与写入（mutagen）
    ├── decrypt.py           # 解密核心逻辑（Frida）
    ├── convert.py           # 格式转换核心逻辑（ffmpeg）
    └── clean.py             # 统一清理（空歌词 + 空目录 + 重复歌曲）
```

---

## 环境依赖

### Python 依赖

```bash
pip install frida frida-tools mutagen
```

| 依赖 | 用途 | 是否必须 |
|------|------|----------|
| `frida` | 调用 QQ 音乐进程内的解密函数 | 解密功能必须 |
| `mutagen` | 音频元数据（标签）读写 | 推荐安装 |

### 外部工具

| 工具 | 用途 | 是否必须 |
|------|------|----------|
| [ffmpeg](https://ffmpeg.org/download.html) | 格式转换、音频信息探测 | 格式转换必须 |

> 确保 `ffmpeg` 和 `ffprobe` 已加入系统 `PATH` 环境变量。

### 运行环境

- **操作系统**：Windows（解密功能依赖 QQ 音乐桌面版进程）
- **QQ 音乐**：需提前启动并登录（解密时通过 Frida attach 到 `QQMusic.exe`）

---

## 快速开始

```bash
# 查看帮助
python cli_main.py -h

# 列出默认下载目录的歌曲
python cli_main.py list
```

---

## 命令详解

### 1. `list` — 列出歌曲文件

```bash
# 列出默认下载目录（~/Music/VipSongsDownload）的歌曲
python cli_main.py list

# 列出指定目录
python cli_main.py list ./my_music

# 只列出 mp3 和 flac 文件
python cli_main.py list ./my_music -e mp3,flac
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
python cli_main.py decrypt -i ./encrypted

# 解密并删除原始加密文件（替换模式）
python cli_main.py decrypt -i ./encrypted --replace

# 解密到指定输出目录
python cli_main.py decrypt -i ./encrypted -o ./decrypted

# 解密并转换为 MP3 格式
python cli_main.py decrypt -i ./encrypted -o ./mp3 -f mp3

# 解密 + 转换 + 替换
python cli_main.py decrypt -i ./encrypted -o ./mp3 -f mp3 --replace
```

| 参数 | 说明 |
|------|------|
| `-i, --input` | 输入目录（包含 `.mflac`/`.mgg` 文件） |
| `-o, --output` | 输出目录（不指定则输出到源文件所在目录） |
| `-f, --format` | 输出格式：`mp3`, `flac`, `ogg`, `wav`, `m4a` |
| `--replace` | 替换模式：解密成功后删除原始加密文件 |

> ⚠️ 使用 `--replace` 前请确保已备份重要文件。未指定 `-o` 时启用替换模式会要求二次确认。

---

### 3. `convert` — 格式转换

基于 ffmpeg 的智能格式转换，自动根据源文件品质选择最优编码参数。

```bash
# 转换单个文件
python cli_main.py convert -i song.flac -f mp3

# 批量转换（输出到各源文件所在目录）
python cli_main.py convert -i ./flac -f mp3

# 批量转换到指定目录（保持目录结构）
python cli_main.py convert -i ./flac -o ./mp3 -f mp3

# 转换后删除源文件
python cli_main.py convert -i song.flac -f mp3 --replace
```

| 参数 | 说明 |
|------|------|
| `-i, --input` | 输入文件或目录（必须） |
| `-o, --output` | 输出目录（不指定则输出到源文件所在目录） |
| `-f, --format` | 输出格式，默认 `mp3` |
| `--replace` | 转换成功后删除源文件 |

**支持的格式**：`mp3` / `flac` / `ogg` / `wav` / `m4a`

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
python cli_main.py clean-lrc ./lyrics

# 自动确认，无需交互
python cli_main.py clean-lrc ./lyrics -y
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
python cli_main.py clean-dirs ./music

# 预览模式：只列出空文件夹，不实际删除
python cli_main.py clean-dirs ./music --dry-run

# 自动确认
python cli_main.py clean-dirs ./music -y
```

| 参数 | 说明 |
|------|------|
| `directory` | 扫描目录 |
| `-y, --yes` | 自动确认 |
| `--dry-run` | 预览模式 |

---

### 6. `dedup` — 删除重复歌曲

基于文件内容 MD5 哈希检测重复文件，支持三种模式：

```bash
# 手动模式：每组重复提示选择删除哪个
python cli_main.py dedup ./music

# 自动模式：同目录下保留文件名最短的，删除较长的
python cli_main.py dedup ./music -y

# 预览模式：只列出重复文件
python cli_main.py dedup ./music --dry-run

# 指定扫描的文件类型
python cli_main.py dedup ./music -e mp3,flac -y
```

| 参数 | 说明 |
|------|------|
| `directory` | 扫描目录 |
| `-e, --extensions` | 扩展名筛选，逗号分隔 |
| `-y, --yes` | 自动模式 |
| `--dry-run` | 预览模式 |

**自动模式规则**：
- 仅处理同一目录内的重复文件
- 保留文件名最短的文件，删除其余
- 跨目录重复不自动处理（避免误删不同专辑中的同名歌曲）

---

## 注意事项

1. **解密前请启动 QQ 音乐**：解密功能通过 Frida attach 到 `QQMusic.exe` 进程，需确保 QQ 音乐已运行。
2. **ffmpeg 需提前安装**：格式转换和指定输出格式的解密功能依赖 ffmpeg。
3. **替换模式请谨慎**：`--replace` 参数会在操作成功后删除源文件，建议先备份或使用 `--dry-run` 预览。
4. **hook_qq_music.js**：解密功能依赖同目录下的 `hook_qq_music.js` 脚本文件，请勿删除。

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
