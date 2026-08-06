# -*- coding: utf-8 -*-
"""
重复歌曲检测与清理模块（基于内容 MD5 哈希）
"""
import logging
import os
from typing import Optional, Dict, List, Set

from .config import DEDUP_DEFAULT_EXTENSIONS, OperationResult
from .utils import validate_directory, calculate_file_hash

logger = logging.getLogger(__name__)


def find_duplicate_songs(
    directory: str,
    extensions: Optional[Set[str]] = None,
) -> Dict[str, List[str]]:
    """
    查找目录下的重复歌曲文件。

    Args:
        directory: 要扫描的目录路径
        extensions: 文件扩展名集合，None 使用默认值

    Returns:
        {hash: [file_path1, file_path2, ...]}，仅包含有重复的项
    """
    if extensions is None:
        extensions = DEDUP_DEFAULT_EXTENSIONS

    hash_map: Dict[str, List[str]] = {}
    file_count = 0

    for root, _, files in os.walk(directory):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in extensions:
                continue
            file_path = os.path.join(root, file)
            file_count += 1
            file_hash = calculate_file_hash(file_path)
            if file_hash:
                hash_map.setdefault(file_hash, []).append(file_path)

    logger.info("共扫描 %d 个音频文件", file_count)
    return {h: paths for h, paths in hash_map.items() if len(paths) > 1}


def delete_duplicate_songs(
    directory: str,
    extensions: Optional[Set[str]] = None,
    dry_run: bool = False,
    auto_delete: bool = False,
) -> OperationResult:
    """
    删除目录下的重复歌曲文件。

    Args:
        directory: 要扫描的目录路径
        extensions: 文件扩展名集合
        dry_run: True 时只打印不删除
        auto_delete: True 时自动删除同目录下文件名较长的文件；否则手动选择

    Returns:
        OperationResult
    """
    result = OperationResult()

    if not validate_directory(directory):
        return result

    logger.info("开始扫描重复歌曲: %s", directory)
    duplicates = find_duplicate_songs(directory, extensions)

    if not duplicates:
        print("未发现重复歌曲")
        return result

    skipped_cross_dir = 0
    print("-" * 50)

    for file_hash, paths in duplicates.items():
        paths.sort()

        # ---------- 预览模式 ----------
        if dry_run:
            print(f"\n重复组 (MD5: {file_hash}):")
            for p in paths:
                print(f"  {p}")
            continue

        # ---------- 自动模式 ----------
        if auto_delete:
            dir_groups: Dict[str, List[str]] = {}
            for p in paths:
                d = os.path.dirname(p)
                dir_groups.setdefault(d, []).append(p)

            for d, group in dir_groups.items():
                if len(group) < 2:
                    continue
                group.sort(key=lambda x: (len(os.path.basename(x)), os.path.basename(x)))
                keep = group[0]
                print(f"\n重复组 (MD5: {file_hash}) [同目录: {d}]:")
                print(f"  保留: {keep}")
                for dup in group[1:]:
                    try:
                        os.remove(dup)
                        print(f"  已删除: {dup}")
                        result.deleted_count += 1
                    except Exception as e:
                        logger.error("删除失败 %s: %s", dup, e)
                        result.error_count += 1

            if len(dir_groups) > 1:
                skipped_cross_dir += 1
                print(f"\n重复组 (MD5: {file_hash}) [跨目录重复，自动模式跳过]:")
                for d, group in dir_groups.items():
                    group.sort(key=lambda x: (len(os.path.basename(x)), os.path.basename(x)))
                    print(f"  {group[0]}")

        # ---------- 手动模式 ----------
        else:
            print(f"\n重复组 (MD5: {file_hash}):")
            for idx, p in enumerate(paths, 1):
                print(f"  [{idx}] {p}")
            print("  [s] 跳过本组")

            while True:
                choice = input("请输入要删除的文件编号（多个用逗号分隔，s 跳过）: ").strip().lower()
                if choice in ("s", ""):
                    print("  已跳过")
                    break
                try:
                    indices = [int(x.strip()) for x in choice.split(",") if x.strip()]
                    if all(1 <= i <= len(paths) for i in indices):
                        for idx in indices:
                            target = paths[idx - 1]
                            try:
                                os.remove(target)
                                print(f"  已删除: {target}")
                                result.deleted_count += 1
                            except Exception as e:
                                logger.error("删除失败 %s: %s", target, e)
                                result.error_count += 1
                        break
                    else:
                        print("  存在无效编号，请重新输入")
                except ValueError:
                    print("  输入无效，请重新输入（或输入 s 跳过）")

    print("-" * 50)
    print("扫描完成!")
    dup_groups = len(duplicates)
    dup_files = sum(len(v) - 1 for v in duplicates.values())
    print(f"发现 {dup_groups} 组重复，共 {dup_files} 个冗余文件")

    if dry_run:
        print("预览模式，未实际删除")
    else:
        print(f"共删除 {result.deleted_count} 个重复文件")
        if auto_delete and skipped_cross_dir > 0:
            print(f"跨目录重复组 {skipped_cross_dir} 组（自动模式已跳过）")
    if result.error_count > 0:
        print(f"{result.error_count} 个文件删除失败")

    return result