# -*- coding: utf-8 -*-
"""
空文件夹清理模块
"""
import logging
import os

from .config import OperationResult
from .utils import validate_directory

logger = logging.getLogger(__name__)


def delete_empty_directories(directory: str, dry_run: bool = False) -> OperationResult:
    """
    递归删除目录下的所有空文件夹（自底向上）。

    Args:
        directory: 要扫描的目录路径
        dry_run: True 时只打印不删除

    Returns:
        OperationResult
    """
    result = OperationResult()

    if not validate_directory(directory):
        return result

    logger.info("开始扫描空文件夹: %s", directory)
    print("-" * 50)

    for root, dirs, files in os.walk(directory, topdown=False):
        for dir_name in dirs:
            dir_path = os.path.join(root, dir_name)
            try:
                if not os.listdir(dir_path):
                    if dry_run:
                        print(f"[预览] 将删除: {dir_path}")
                    else:
                        os.rmdir(dir_path)
                        print(f"已删除: {dir_path}")
                    result.deleted_count += 1
            except Exception as e:
                logger.error("删除失败 %s: %s", dir_path, e)
                result.error_count += 1

    print("-" * 50)
    print("扫描完成!")
    if dry_run:
        print(f"共发现 {result.deleted_count} 个空文件夹（预览模式，未实际删除）")
    else:
        print(f"共删除 {result.deleted_count} 个空文件夹")
    if result.error_count > 0:
        print(f"{result.error_count} 个文件夹删除失败")

    return result