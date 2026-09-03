# -*- coding: utf-8 -*-
"""
全局配置与常量定义
集中管理默认路径、扩展名、支持格式等，便于统一维护与扩展。
"""
import os
from dataclasses import dataclass, field
from typing import Set, List

# ==================== 默认路径 ====================
DEFAULT_DOWNLOAD_DIR = os.path.join(
    os.path.expanduser("~"), "Music", "VipSongsDownload"
)

# ==================== 文件扩展名 ====================
# 解密模块关注的加密格式
ENCRYPTED_EXTENSIONS: Set[str] = {".mflac", ".mgg"}

# 扫描 / 列表默认关注的音频格式
DEFAULT_AUDIO_EXTENSIONS: Set[str] = {
    ".mflac", ".mgg", ".ogg", ".flac", ".mp3", ".m4a", ".wav",
    ".aac", ".opus", ".wma",
}

# 格式转换支持的输入格式
CONVERT_INPUT_EXTENSIONS: Set[str] = {
    ".flac", ".ogg", ".mp3", ".wav", ".m4a", ".aac", ".opus", ".wma",
}

# 格式转换支持的输出格式
SUPPORTED_OUTPUT_FORMATS: List[str] = [
    "mp3", "flac", "m4a", "wav", "aac", "opus", "ogg", "wma",
]

# 重复歌曲检测默认扩展名
DEDUP_DEFAULT_EXTENSIONS: Set[str] = {
    ".mp3", ".flac", ".ogg", ".wav", ".m4a", ".aac", ".opus", ".wma",
    ".mflac", ".mgg",
}

# ==================== 歌词相关 ====================
# 判定为"空歌词"的目标文本
EMPTY_LRC_CONTENT = "[00:00:00]此歌曲为没有填词的纯音乐，请您欣赏"

# ==================== Frida 相关 ====================
FRIDA_SCRIPT_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "hook_qq_music.js")
FRIDA_TARGET_PROCESS = "QQMusic.exe"
FRIDA_LOAD_TIMEOUT_SECONDS = 2.0
FRIDA_LOAD_POLL_INTERVAL = 0.2

# ==================== ffmpeg 相关 ====================
FFMPEG_CHECK_TIMEOUT = 5
FFPROBE_TIMEOUT = 10
FFMPEG_CONVERT_TIMEOUT = 60

# ==================== 哈希计算 ====================
HASH_CHUNK_SIZE = 8192


@dataclass
class DecryptConfig:
    """解密任务的运行配置"""
    input_dir: str
    output_dir: str | None = None
    output_format: str | None = None
    replace_mode: bool = False


@dataclass
class ConvertConfig:
    """格式转换任务的运行配置"""
    input_path: str
    output_dir: str | None = None
    output_format: str = "mp3"
    replace_mode: bool = False


@dataclass
class OperationResult:
    """统一的操作结果封装，便于上层统计与展示"""
    success_count: int = 0
    fail_count: int = 0
    skip_count: int = 0
    deleted_count: int = 0
    error_count: int = 0
    details: list = field(default_factory=list)

    @property
    def total_processed(self) -> int:
        return self.success_count + self.fail_count + self.skip_count

    def summary(self) -> str:
        parts = []
        if self.success_count:
            parts.append(f"成功 {self.success_count}")
        if self.skip_count:
            parts.append(f"跳过 {self.skip_count}")
        if self.fail_count:
            parts.append(f"失败 {self.fail_count}")
        if self.deleted_count:
            parts.append(f"删除 {self.deleted_count}")
        if self.error_count:
            parts.append(f"错误 {self.error_count}")
        return ", ".join(parts) if parts else "无操作"
