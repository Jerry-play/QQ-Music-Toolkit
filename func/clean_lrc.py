# -*- coding: utf-8 -*-
"""
空歌词文件清理模块
"""
import logging
import os

from .config import EMPTY_LRC_CONTENT, OperationResult
from .utils import validate_directory

logger = logging.getLogger(__name__)


def should_delete_lrc(file_path: str) -> bool:
    """
    检查 lrc 文件是否为"空歌词"（内容匹配目标文本）。

    Args:
        file_path: lrc 文件路径

    Returns:
        如果内容匹配空歌词文本返回 True
    """
    for encoding in ("utf-8", "gbk"):
        try:
            with open(file_path, "r", encoding=encoding) as f:
                content = f.read().strip()
                return content == EMPTY_LRC_CONTENT
        except UnicodeDecodeError:
            continue
        except Exception as e:
            logger.error("读取文件失败 %s: %s", file_path, e)
            return False
    return False


def delete_empty_lrc_files(directory: str) -> OperationResult:
    """
    遍历目录并删除空歌词文件。

    Args:
        directory: 要扫描的目录路径

    Returns:
        OperationResult
    """
    result = OperationResult()

    if not validate_directory(directory):
        return result

    logger.info("开始扫描目录: %s", directory)
    print("-" * 50)

    for root, _, files in os.walk(directory):
        for filename in files:
            if filename.lower().endswith(".lrc"):
                file_path = os.path.join(root, filename)
                if should_delete_lrc(file_path):
                    try:
                        os.remove(file_path)
                        print(f"已删除: {file_path}")
                        result.deleted_count += 1
                    except Exception as e:
                        logger.error("删除失败 %s: %s", file_path, e)
                        result.error_count += 1

    print("-" * 50)
    print(f"扫描完成! 共删除 {result.deleted_count} 个文件")
    if result.error_count > 0:
        print(f"{result.error_count} 个文件删除失败")

    return result