# -*- coding: utf-8 -*-
"""
音频元数据提取与写入（基于 mutagen）
"""
import logging
import os
from typing import Dict

try:
    from mutagen.mp3 import MP3
    from mutagen.id3 import ID3, TIT2, TPE1, TALB, TDRC, TCON, TRCK
    from mutagen.flac import FLAC
    from mutagen.oggvorbis import OggVorbis
    MUTAGEN_AVAILABLE = True
except ImportError:
    MUTAGEN_AVAILABLE = False

logger = logging.getLogger(__name__)

# 支持的元数据字段
_METADATA_FIELDS = ("title", "artist", "album", "date", "genre", "tracknumber")


def extract_metadata(input_file: str) -> Dict[str, str]:
    """
    从音频文件中提取元数据。

    Args:
        input_file: 输入文件路径

    Returns:
        元数据字典，如 {'title': ..., 'artist': ...}；失败返回空字典
    """
    if not MUTAGEN_AVAILABLE:
        return {}

    try:
        ext = os.path.splitext(input_file)[1].lower()
        metadata: Dict[str, str] = {}

        if ext == ".ogg":
            audio = OggVorbis(input_file)
            for field in _METADATA_FIELDS:
                if field in audio:
                    metadata[field] = str(audio[field][0])

        elif ext in (".flac", ".mflac"):
            audio = FLAC(input_file)
            for field in _METADATA_FIELDS:
                if field in audio:
                    metadata[field] = str(audio[field][0])

        else:
            # 尝试按 MP3 / ID3 读取
            try:
                audio = MP3(input_file, ID3=ID3)
                if audio.tags:
                    tag_map = {
                        "TIT2": "title",
                        "TPE1": "artist",
                        "TALB": "album",
                        "TDRC": "date",
                        "TCON": "genre",
                    }
                    for tag_key, field_name in tag_map.items():
                        if tag_key in audio.tags:
                            metadata[field_name] = str(audio.tags[tag_key])
            except Exception:
                pass

        if metadata:
            logger.info("提取到元数据: %s", metadata)
        return metadata

    except Exception as e:
        logger.warning("提取元数据失败: %s", e)
        return {}


def write_mp3_metadata(output_file: str, metadata: Dict[str, str]) -> bool:
    """
    为 MP3 文件写入 ID3 元数据。

    Args:
        output_file: MP3 文件路径
        metadata: 元数据字典

    Returns:
        是否写入成功
    """
    if not MUTAGEN_AVAILABLE or not metadata:
        return False

    try:
        try:
            audio = MP3(output_file, ID3=ID3)
        except Exception:
            audio = MP3(output_file)
            audio.add_tags()

        frame_map = {
            "title": TIT2,
            "artist": TPE1,
            "album": TALB,
            "date": TDRC,
            "genre": TCON,
            "tracknumber": TRCK,
        }
        for field_name, frame_cls in frame_map.items():
            if field_name in metadata:
                audio.tags[frame_cls.__name__ if field_name != "tracknumber" else "TRCK"] = (
                    frame_cls(encoding=3, text=metadata[field_name])
                )

        audio.save()
        logger.info("✅ 元数据写入成功: %s", list(metadata.keys()))
        return True

    except Exception as e:
        logger.error("写入元数据失败: %s", e)
        return False