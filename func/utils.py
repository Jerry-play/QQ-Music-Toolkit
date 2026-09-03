# -*- coding: utf-8 -*-
"""
通用工具函数
提供 ffmpeg 检测、文件哈希、目录辅助等跨模块复用的基础能力。
"""
import hashlib
import json
import logging
import os
import shutil
import subprocess
import sys
from typing import Optional, Dict, Any

from .config import (
    HASH_CHUNK_SIZE,
    FFMPEG_CHECK_TIMEOUT,
    FFPROBE_TIMEOUT,
)

logger = logging.getLogger(__name__)


# ==================== ffmpeg / ffprobe ====================

def get_media_tool_path(tool_name: str) -> Optional[str]:
    """Locate ffmpeg/ffprobe from a packaged EXE or the system PATH."""
    executable_name = tool_name + (".exe" if os.name == "nt" else "")

    # PyInstaller one-file builds extract bundled binaries into ``sys._MEIPASS``.
    bundle_dir = getattr(sys, "_MEIPASS", None)
    if bundle_dir:
        bundled_path = os.path.join(bundle_dir, executable_name)
        if os.path.isfile(bundled_path):
            return bundled_path

    # Also support a portable one-folder layout with the tools beside the EXE.
    if getattr(sys, "frozen", False):
        adjacent_path = os.path.join(os.path.dirname(sys.executable), executable_name)
        if os.path.isfile(adjacent_path):
            return adjacent_path

    return shutil.which(tool_name)


def _no_window_flags() -> int:
    """Prevent ffmpeg from opening a console window in the packaged GUI."""
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return 0

def check_ffmpeg() -> bool:
    """检查 ffmpeg 是否可用（EXE 内置或在 PATH 中）。"""
    ffmpeg_path = get_media_tool_path("ffmpeg")
    if not ffmpeg_path:
        return False
    try:
        result = subprocess.run(
            [ffmpeg_path, "-version"],
            capture_output=True,
            text=False,
            timeout=FFMPEG_CHECK_TIMEOUT,
            creationflags=_no_window_flags(),
        )
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def get_audio_info(input_file: str) -> Optional[Dict[str, Any]]:
    """
    使用 ffprobe 获取音频文件的技术信息。

    Args:
        input_file: 输入文件路径

    Returns:
        包含音频信息的字典，失败返回 None。
        字段: bitrate(bps), sample_rate, bits_per_sample, codec, channels
    """
    if not check_ffmpeg():
        return None
    ffprobe_path = get_media_tool_path("ffprobe")
    if not ffprobe_path:
        logger.warning("未检测到 ffprobe，无法读取音频信息")
        return None
    try:
        cmd = [
            ffprobe_path, "-v", "error",
            "-show_entries",
            "stream=bit_rate,sample_rate,bits_per_sample,codec_name,channels",
            "-of", "json",
            input_file,
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=False,
            timeout=FFPROBE_TIMEOUT,
            creationflags=_no_window_flags(),
        )
        if result.returncode != 0:
            stderr = result.stderr.decode("utf-8", errors="ignore")
            logger.warning("ffprobe 执行失败: %s", stderr)
            return None

        info = json.loads(result.stdout.decode("utf-8", errors="ignore"))
        streams = info.get("streams")
        if not streams:
            return None

        stream = streams[0]
        audio_info = {
            "bitrate": int(stream["bit_rate"]) if stream.get("bit_rate") else None,
            "sample_rate": int(stream.get("sample_rate", 44100)),
            "bits_per_sample": (
                int(stream["bits_per_sample"]) if stream.get("bits_per_sample") else None
            ),
            "codec": stream.get("codec_name", "unknown"),
            "channels": int(stream.get("channels", 2)),
        }
        logger.debug("音频信息: %s", audio_info)
        return audio_info
    except Exception as e:
        logger.warning("获取音频信息失败: %s", e)
        return None


# ==================== 文件哈希 ====================

def calculate_file_hash(file_path: str, chunk_size: int = HASH_CHUNK_SIZE) -> Optional[str]:
    """
    计算文件的 MD5 哈希值（分块读取，适用于大文件）。

    Args:
        file_path: 文件路径
        chunk_size: 每次读取的块大小

    Returns:
        MD5 十六进制字符串，失败返回 None
    """
    hasher = hashlib.md5()
    try:
        with open(file_path, "rb") as f:
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception as e:
        logger.error("计算哈希失败 %s: %s", file_path, e)
        return None


# ==================== 目录 / 路径辅助 ====================

def ensure_dir(path: str) -> str:
    """确保目录存在，不存在则创建。返回绝对路径。"""
    abs_path = os.path.abspath(path)
    os.makedirs(abs_path, exist_ok=True)
    return abs_path


def validate_directory(directory: str) -> bool:
    """校验目录是否存在且为目录，不满足时记录日志并返回 False。"""
    if not os.path.exists(directory):
        logger.error("目录不存在: %s", directory)
        return False
    if not os.path.isdir(directory):
        logger.error("路径不是目录: %s", directory)
        return False
    return True


def normalize_extensions(extensions: Optional[list[str]]) -> Optional[set[str]]:
    """
    将用户输入的扩展名列表规范化为小写、带点前缀的集合。

    Args:
        extensions: 扩展名列表，如 ["mp3", ".flac"]；None 则返回 None

    Returns:
        规范化后的集合，或 None
    """
    if extensions is None:
        return None
    result = set()
    for ext in extensions:
        ext = ext.lower().strip()
        if not ext.startswith("."):
            ext = "." + ext
        result.add(ext)
    return result
