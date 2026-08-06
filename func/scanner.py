# -*- coding: utf-8 -*-
"""
文件扫描与歌曲列表功能
"""
import logging
import os
from typing import Optional, List

from .config import DEFAULT_DOWNLOAD_DIR, DEFAULT_AUDIO_EXTENSIONS
from .utils import validate_directory, normalize_extensions

logger = logging.getLogger(__name__)


def list_download_songs(
    directory: Optional[str] = None,
    extensions: Optional[List[str]] = None,
) -> int:
    """
    列出指定目录下的歌曲文件。

    Args:
        directory: 扫描目录，None 时使用默认下载目录
        extensions: 扩展名筛选列表，None 时使用默认扩展名集合

    Returns:
        找到的文件数量
    """
    # 确定扫描目录
    if directory is None:
        download_dir = DEFAULT_DOWNLOAD_DIR
        if not os.path.exists(download_dir):
            logger.warning("默认下载目录不存在: %s，请通过参数指定目录", download_dir)
            return 0
    else:
        download_dir = directory

    if not validate_directory(download_dir):
        return 0

    # 确定扩展名
    if extensions is not None:
        exts = normalize_extensions(extensions) or DEFAULT_AUDIO_EXTENSIONS
    else:
        exts = DEFAULT_AUDIO_EXTENSIONS

    logger.info("扫描目录: %s", download_dir)
    logger.info("文件类型: %s", ", ".join(sorted(exts)))

    count = 0
    for root, _, files in os.walk(download_dir):
        for file in files:
            if os.path.splitext(file)[1].lower() in exts:
                count += 1
                full_path = os.path.join(root, file)
                rel = os.path.relpath(full_path, download_dir)
                print(f"{count:4d}. {rel}")

    logger.info("共找到 %d 个文件", count)
    return count