# -*- coding: utf-8 -*-
"""
func 包 - QQ 音乐下载辅助工具功能模块
"""
from .config import (
    DecryptConfig,
    ConvertConfig,
    OperationResult,
    SUPPORTED_OUTPUT_FORMATS,
)
from .utils import check_ffmpeg, calculate_file_hash, get_audio_info
from .scanner import list_download_songs
from .decrypt import run_decrypt, run_decrypt_files, decrypt_with_replace
from .convert import (
    convert_with_ffmpeg,
    convert_single_file,
    run_convert_files,
    convert_directory,
)
from .clean_lrc import delete_empty_lrc_files
from .clean_dirs import delete_empty_directories
from .dedup import delete_duplicate_songs

__all__ = [
    "DecryptConfig",
    "ConvertConfig",
    "OperationResult",
    "SUPPORTED_OUTPUT_FORMATS",
    "check_ffmpeg",
    "calculate_file_hash",
    "get_audio_info",
    "list_download_songs",
    "run_decrypt",
    "run_decrypt_files",
    "decrypt_with_replace",
    "convert_with_ffmpeg",
    "convert_single_file",
    "run_convert_files",
    "convert_directory",
    "delete_empty_lrc_files",
    "delete_empty_directories",
    "delete_duplicate_songs",
]
