# -- coding: utf-8 --
"""
重复歌曲检测与清理模块（基于文件名匹配，保留模式删除）
"""
import logging
import os
from typing import Optional, Dict, List, Set, Tuple

from .config import DEDUP_DEFAULT_EXTENSIONS, OperationResult
from .utils import validate_directory

logger = logging.getLogger(__name__)


def _normalize_name(filename: str) -> str:
    """规范化文件名（去除扩展名、转小写、去除首尾空格）"""
    base = os.path.splitext(filename)[0]
    return base.strip().lower()


def _get_tag(audio, keys: List[str]) -> str:
    """尝试从多种 key 中获取标签值"""
    for key in keys:
        try:
            val = audio.get(key)
            if val:
                if isinstance(val, list):
                    return str(val[0]).strip()
                return str(val).strip()
        except Exception:
            continue
    return ""


def get_audio_metadata(file_path: str) -> Optional[Dict[str, str]]:
    """
    读取音频文件的元数据信息。

    Returns:
        包含 title, artist, album, duration, size 的字典，或 None
    """
    try:
        file_size = os.path.getsize(file_path)
    except OSError:
        file_size = 0

    info = {
        "title": "",
        "artist": "",
        "album": "",
        "duration": "",
        "size": _format_size(file_size),
    }

    try:
        from mutagen import File as MutagenFile
        audio = MutagenFile(file_path)
        if audio is None or audio.info is None:
            return info

        duration_sec = audio.info.length
        minutes = int(duration_sec // 60)
        seconds = int(duration_sec % 60)
        info["duration"] = f"{minutes}:{seconds:02d}"

        info["title"] = _get_tag(audio, ["TIT2", "title", "\xa9nam", "TITLE"])
        info["artist"] = _get_tag(audio, ["TPE1", "artist", "\xa9ART", "ARTIST"])
        info["album"] = _get_tag(audio, ["TALB", "album", "\xa9alb", "ALBUM"])
    except Exception as e:
        logger.debug("读取元数据失败 %s: %s", file_path, e)

    return info


def _format_size(size_bytes: int) -> str:
    """格式化文件大小"""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.2f} MB"


def find_duplicate_songs(
    directory: str,
    extensions: Optional[Set[str]] = None,
) -> Dict[str, List[str]]:
    """
    查找目录下的重复歌曲文件（基于文件名匹配）。

    Args:
        directory: 要扫描的目录路径
        extensions: 文件扩展名集合，None 使用默认值

    Returns:
        {normalized_name: [file_path1, file_path2, ...]}，仅包含有重复的项
    """
    if extensions is None:
        extensions = DEDUP_DEFAULT_EXTENSIONS

    name_map: Dict[str, List[str]] = {}
    file_count = 0

    for root, _, files in os.walk(directory):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in extensions:
                continue

            file_path = os.path.join(root, file)
            file_count += 1

            name_key = _normalize_name(file)
            name_map.setdefault(name_key, []).append(file_path)

    logger.info("共扫描 %d 个音频文件", file_count)

    return {name: paths for name, paths in name_map.items() if len(paths) > 1}


def delete_duplicate_songs(
    directory: str,
    extensions: Optional[Set[str]] = None,
    dry_run: bool = False,
) -> OperationResult:
    """
    删除目录下的重复歌曲文件（保留模式：用户选择保留哪个文件）。

    Args:
        directory: 要扫描的目录路径
        extensions: 文件扩展名集合
        dry_run: True 时只打印不删除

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

    print("-" * 50)

    for name_key, paths in duplicates.items():
        paths.sort()

        # ---------- 预览模式 ----------
        if dry_run:
            print(f"\n重复组 [{name_key}]:")
            for p in paths:
                meta = get_audio_metadata(p)
                print(f"  {p}")
                if meta:
                    print(f"    标题: {meta['title'] or '(无)'} | "
                          f"艺术家: {meta['artist'] or '(无)'} | "
                          f"专辑: {meta['album'] or '(无)'} | "
                          f"时长: {meta['duration'] or '?'} | "
                          f"大小: {meta['size']}")
            continue

        # ---------- 保留模式（手动） ----------
        print(f"\n重复组 [{name_key}] ({len(paths)} 个文件):")
        for idx, p in enumerate(paths, 1):
            meta = get_audio_metadata(p)
            print(f"  [{idx}] {p}")
            if meta:
                print(f"      标题: {meta['title'] or '(无)'} | "
                      f"艺术家: {meta['artist'] or '(无)'} | "
                      f"专辑: {meta['album'] or '(无)'} | "
                      f"时长: {meta['duration'] or '?'} | "
                      f"大小: {meta['size']}")
        print(f"  [s] 跳过本组")

        while True:
            choice = input("请输入要保留的文件编号（多个用逗号分隔，s 跳过）: ").strip().lower()

            if choice in ("s", ""):
                print("  已跳过")
                break

            try:
                indices = [int(x.strip()) for x in choice.split(",") if x.strip()]
                if not indices:
                    print("  输入为空，请重新输入")
                    continue

                if all(1 <= i <= len(paths) for i in indices):
                    keep_indices = set(indices)
                    deleted_any = False
                    for idx, p in enumerate(paths, 1):
                        if idx not in keep_indices:
                            try:
                                os.remove(p)
                                print(f"  已删除: {p}")
                                result.deleted_count += 1
                                deleted_any = True
                            except Exception as e:
                                logger.error("删除失败 %s: %s", p, e)
                                result.error_count += 1
                    if not deleted_any:
                        print("  所有文件均已保留，无需删除")
                    break
                else:
                    print(f"  存在无效编号（有效范围 1-{len(paths)}），请重新输入")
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

    if result.error_count > 0:
        print(f"{result.error_count} 个文件删除失败")

    return result