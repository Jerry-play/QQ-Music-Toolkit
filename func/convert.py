# -*- coding: utf-8 -*-
"""
音频格式转换模块（基于 ffmpeg）
"""
import logging
import os
import subprocess
from typing import Optional, List, Dict, Any, Iterable

from .config import (
    CONVERT_INPUT_EXTENSIONS,
    FFMPEG_CONVERT_TIMEOUT,
    OperationResult,
    SUPPORTED_OUTPUT_FORMATS,
)
from .metadata import extract_metadata, write_mp3_metadata
from .utils import (
    _no_window_flags,
    check_ffmpeg,
    ensure_dir,
    get_audio_info,
    get_media_tool_path,
)

logger = logging.getLogger(__name__)

# 无损编码器列表
_LOSSLESS_CODECS = {"flac", "alac", "ape", "wavpack", "pcm_s16le", "pcm_s24le", "pcm_f32le"}


# ==================== 编码参数计算 ====================

def calculate_quality_params(
    source_info: Optional[Dict[str, Any]],
    output_format: str,
    input_file: Optional[str] = None,
) -> List[str]:
    """
    根据源文件信息计算目标格式的 ffmpeg 编码参数。

    Args:
        source_info: 源文件音频信息字典（可为 None）
        output_format: 目标格式
        input_file: 输入文件路径（用于检测扩展名）

    Returns:
        ffmpeg 编码参数列表
    """
    params: List[str] = []

    if source_info is None:
        logger.info("无法检测源文件信息，使用默认高质量参数")
        defaults = {
            "mp3": ["-codec:a", "libmp3lame", "-q:a", "2"],
            "flac": ["-codec:a", "flac", "-compression_level", "5"],
            "ogg": ["-codec:a", "libvorbis", "-q:a", "6"],
            "wav": ["-codec:a", "pcm_s16le"],
            "m4a": ["-codec:a", "aac", "-b:a", "256k"],
            "aac": ["-codec:a", "aac", "-b:a", "256k"],
            "opus": ["-codec:a", "libopus", "-b:a", "160k", "-vbr", "on"],
            "wma": ["-codec:a", "wmav2", "-b:a", "192k"],
        }
        return defaults.get(output_format, ["-codec:a", "copy"])

    source_bitrate = source_info.get("bitrate")
    source_codec = source_info.get("codec", "")
    source_bits = source_info.get("bits_per_sample", 16)
    is_lossless = source_codec in _LOSSLESS_CODECS
    source_ext = os.path.splitext(input_file)[1].lower() if input_file else ""

    if output_format == "mp3":
        params.extend(["-codec:a", "libmp3lame"])
        if source_codec == "vorbis" or source_ext == ".ogg":
            params.extend(_ogg_to_mp3_params(source_bitrate))
        elif is_lossless:
            params.extend(["-q:a", "2"])
            logger.info("检测到无损源文件，使用 MP3 VBR 高质量模式 (~190-210kbps)")
        elif source_bitrate:
            params.extend(_bitrate_based_mp3_params(source_bitrate))
        else:
            params.extend(["-q:a", "2"])

    elif output_format == "flac":
        params.extend(["-codec:a", "flac", "-compression_level", "5"])
        if is_lossless:
            logger.info("无损转无损，保持原始品质")
        else:
            logger.info("有损转无损（FLAC），注意：不会提升音质，仅改变容器格式")

    elif output_format == "ogg":
        params.extend(["-codec:a", "libvorbis"])
        if is_lossless:
            params.extend(["-q:a", "6"])
            logger.info("检测到无损源文件，使用 OGG 高质量模式")
        elif source_bitrate:
            kbps = source_bitrate // 1000
            if kbps <= 128:
                params.extend(["-q:a", "4"])
            elif kbps <= 192:
                params.extend(["-q:a", "5"])
            else:
                params.extend(["-q:a", "6"])
            logger.info("检测到源码率 %dkbps，选择对应 OGG 质量等级", kbps)
        else:
            params.extend(["-q:a", "6"])

    elif output_format == "wav":
        if source_bits and source_bits >= 24:
            params.extend(["-codec:a", "pcm_s24le"])
            logger.info("检测到 %d 位源文件，使用 24 位 PCM", source_bits)
        else:
            params.extend(["-codec:a", "pcm_s16le"])
            logger.info("使用标准 16 位 PCM (CD 音质)")

    elif output_format in ("m4a", "aac"):
        params.extend(["-codec:a", "aac"])
        if is_lossless:
            params.extend(["-b:a", "256k"])
        elif source_bitrate:
            kbps = source_bitrate // 1000
            if kbps <= 128:
                params.extend(["-b:a", "128k"])
            elif kbps <= 192:
                params.extend(["-b:a", "192k"])
            else:
                params.extend(["-b:a", "256k"])
        else:
            params.extend(["-b:a", "256k"])

    elif output_format == "opus":
        params.extend(["-codec:a", "libopus", "-vbr", "on"])
        if is_lossless:
            params.extend(["-b:a", "160k"])
        elif source_bitrate and source_bitrate <= 128_000:
            params.extend(["-b:a", "96k"])
        else:
            params.extend(["-b:a", "128k"])

    elif output_format == "wma":
        params.extend(["-codec:a", "wmav2"])
        if source_bitrate and source_bitrate <= 128_000:
            params.extend(["-b:a", "128k"])
        else:
            params.extend(["-b:a", "192k"])
    else:
        params.extend(["-codec:a", "copy"])

    return params


def _ogg_to_mp3_params(source_bitrate: Optional[int]) -> List[str]:
    """OGG → MP3 的保守码率策略。"""
    if source_bitrate and source_bitrate > 0:
        source_kbps = source_bitrate // 1000
        target_kbps = int(source_kbps * 0.8)
        target_kbps = max(128, min(target_kbps, 192))
        if target_kbps <= 128:
            target_kbps = 128
        elif target_kbps <= 160:
            target_kbps = 160
        else:
            target_kbps = 192
        logger.info("OGG转MP3: 源码率~%dkbps → 目标码率%dkbps", source_kbps, target_kbps)
        return ["-b:a", f"{target_kbps}k"]
    logger.info("OGG转MP3: 无法检测码率，使用默认 160kbps")
    return ["-b:a", "160k"]


def _bitrate_based_mp3_params(source_bitrate: int) -> List[str]:
    """根据有损源码率选择 MP3 VBR 质量。"""
    kbps = source_bitrate // 1000
    if kbps <= 128:
        logger.info("检测到低码率源 (%dkbps)，使用 MP3 VBR 中等质量", kbps)
        return ["-q:a", "4"]
    elif kbps <= 192:
        logger.info("检测到中码率源 (%dkbps)，使用 MP3 VBR 中高质量", kbps)
        return ["-q:a", "3"]
    else:
        logger.info("检测到高码率源 (%dkbps)，使用 MP3 VBR 高质量", kbps)
        return ["-q:a", "2"]


# ==================== 单文件转换 ====================

def convert_with_ffmpeg(
    input_file: str,
    output_file: str,
    output_format: str = "mp3",
) -> bool:
    """
    使用 ffmpeg 转换单个音频文件。

    Args:
        input_file: 输入文件路径
        output_file: 输出文件路径
        output_format: 输出格式

    Returns:
        是否转换成功
    """
    if not check_ffmpeg():
        logger.error("ffmpeg 未安装或不在系统 PATH 中，请先安装 ffmpeg")
        logger.info("下载地址: https://ffmpeg.org/download.html")
        return False

    ffmpeg_path = get_media_tool_path("ffmpeg")
    if not ffmpeg_path:
        logger.error("无法定位 ffmpeg 可执行文件")
        return False

    try:
        source_metadata = extract_metadata(input_file)
        source_info = get_audio_info(input_file)

        cmd = [ffmpeg_path, "-i", input_file, "-y"]
        cmd.extend(calculate_quality_params(source_info, output_format, input_file))
        cmd.extend(["-map_metadata", "0"])

        # OGG Vorbis → ID3 标签特殊处理
        if (
            output_format.lower() == "mp3"
            and source_info
            and source_info.get("codec") == "vorbis"
        ):
            cmd.extend(["-id3v2_version", "3", "-write_id3v1", "1"])
            logger.info("检测到 OGG Vorbis，启用 ID3v2.3 + ID3v1 标签写入")

        # MP4/M4A faststart
        if output_format.lower() in ("m4a", "mp4"):
            cmd.extend(["-movflags", "+faststart"])

        cmd.append(output_file)
        logger.debug("执行 ffmpeg 命令: %s", " ".join(cmd))

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=False,
            timeout=FFMPEG_CONVERT_TIMEOUT,
            creationflags=_no_window_flags(),
        )

        if result.returncode == 0:
            logger.info("格式转换成功: %s", output_format.upper())
            if output_format.lower() == "mp3" and source_metadata:
                write_mp3_metadata(output_file, source_metadata)
            return True
        else:
            stderr_text = result.stderr.decode("utf-8", errors="ignore")
            logger.error("ffmpeg 转换失败: %s", stderr_text)
            return False

    except subprocess.TimeoutExpired:
        logger.error("ffmpeg 转换超时")
        return False
    except Exception as e:
        logger.error("ffmpeg 转换异常: %s", e)
        return False


def convert_single_file(
    input_file: str,
    output_format: str = "mp3",
    output_dir: Optional[str] = None,
    replace_mode: bool = False,
) -> Optional[str]:
    """
    转换单个音频文件。

    Args:
        input_file: 输入文件路径
        output_format: 输出格式
        output_dir: 输出目录，默认为输入文件所在目录
        replace_mode: 转换成功后是否删除源文件

    Returns:
        输出文件路径，失败返回 None
    """
    if not os.path.exists(input_file):
        logger.error("文件不存在: %s", input_file)
        return None

    if output_dir is None:
        output_dir = os.path.dirname(os.path.abspath(input_file))
    else:
        output_dir = ensure_dir(output_dir)

    base = os.path.splitext(os.path.basename(input_file))[0]
    output_file = os.path.join(output_dir, f"{base}.{output_format.lower()}")

    if os.path.exists(output_file):
        logger.info("文件已存在，跳过: %s", output_file)
        return output_file

    logger.info("开始转换: %s -> %s", os.path.basename(input_file), output_format.upper())
    success = convert_with_ffmpeg(input_file, output_file, output_format)

    if success:
        logger.info("转换成功: %s", output_file)
        if replace_mode:
            try:
                os.remove(input_file)
                logger.info("已删除源文件: %s", input_file)
            except Exception as e:
                logger.warning("删除源文件失败: %s", e)
        return output_file
    else:
        logger.error("转换失败: %s", os.path.basename(input_file))
        return None


# ==================== 批量转换 ====================

def run_convert_files(
    input_files: Iterable[str | os.PathLike[str]],
    output_dir: Optional[str],
    output_format: str = "mp3",
    replace_mode: bool = False,
) -> OperationResult:
    """转换明确选择的一个或多个普通音频文件，且不覆盖现有文件。"""
    result = OperationResult()
    output_format = output_format.lower()
    if output_format not in SUPPORTED_OUTPUT_FORMATS:
        message = f"不支持的输出格式: {output_format}"
        logger.error(message)
        result.fail_count += 1
        result.details.append(message)
        return result

    if not check_ffmpeg():
        message = "需要 ffmpeg 进行格式转换，但未检测到 ffmpeg"
        logger.error(message)
        result.fail_count += 1
        result.details.append(message)
        return result

    if output_dir is not None:
        try:
            output_dir = ensure_dir(output_dir)
        except OSError as exc:
            message = f"无法创建或访问输出目录 {output_dir}: {exc}"
            logger.error(message)
            result.fail_count += 1
            result.details.append(message)
            return result

    seen_paths = set()
    for selected_file in input_files:
        input_file = os.path.abspath(os.fspath(selected_file))
        path_key = os.path.normcase(input_file)
        if path_key in seen_paths:
            message = f"重复选择，已跳过: {input_file}"
            logger.warning(message)
            result.skip_count += 1
            result.details.append(message)
            continue
        seen_paths.add(path_key)

        if not os.path.isfile(input_file):
            message = f"输入文件不存在或不是文件: {input_file}"
            logger.error(message)
            result.fail_count += 1
            result.details.append(message)
            continue

        input_ext = os.path.splitext(input_file)[1].lower()
        if input_ext not in CONVERT_INPUT_EXTENSIONS:
            message = f"不支持直接转换的文件类型，已跳过: {input_file}"
            logger.warning(message)
            result.skip_count += 1
            result.details.append(message)
            continue

        if input_ext.lstrip(".") == output_format:
            message = f"已经是 {output_format.upper()} 格式，已跳过: {input_file}"
            logger.info(message)
            result.skip_count += 1
            result.details.append(message)
            continue

        target_dir = output_dir or os.path.dirname(input_file)
        base_name = os.path.splitext(os.path.basename(input_file))[0]
        output_file = os.path.join(target_dir, f"{base_name}.{output_format}")
        if os.path.exists(output_file):
            message = f"目标文件已存在，已跳过且未覆盖: {output_file}"
            logger.warning(message)
            result.skip_count += 1
            result.details.append(message)
            continue

        try:
            converted_file = convert_single_file(
                input_file,
                output_format=output_format,
                output_dir=target_dir,
                replace_mode=replace_mode,
            )
            if converted_file:
                result.success_count += 1
            else:
                message = f"转换失败: {input_file}"
                result.fail_count += 1
                result.details.append(message)
        except Exception as exc:
            message = f"转换失败: {input_file} -> {exc}"
            logger.error(message)
            result.fail_count += 1
            result.details.append(message)

    logger.info(
        "所选文件转换完成: 成功 %d 个, 跳过 %d 个, 失败 %d 个",
        result.success_count,
        result.skip_count,
        result.fail_count,
    )
    return result

def convert_directory(
    input_dir: str,
    output_dir: Optional[str],
    output_format: str = "mp3",
    replace_mode: bool = False,
) -> OperationResult:
    """
    批量转换目录下的所有音频文件。

    Args:
        input_dir: 输入目录
        output_dir: 输出目录，None 表示输出到各源文件自身所在目录
        output_format: 输出格式
        replace_mode: 转换成功后是否删除源文件

    Returns:
        OperationResult
    """
    result = OperationResult()

    if not os.path.exists(input_dir):
        logger.error("输入目录不存在: %s", input_dir)
        result.fail_count += 1
        return result

    input_dir = os.path.abspath(input_dir)
    if output_dir is not None:
        output_dir = ensure_dir(output_dir)
        logger.info("批量转换: %s -> %s (格式: %s)", input_dir, output_dir, output_format.upper())
    else:
        logger.info("批量转换: %s -> 源文件各自所在目录 (格式: %s)", input_dir, output_format.upper())

    for root, _, files in os.walk(input_dir):
        for file in files:
            ext = os.path.splitext(file)[1].lower()
            if ext not in CONVERT_INPUT_EXTENSIONS:
                continue

            if ext.lstrip(".") == output_format.lower():
                logger.info("已是目标格式，跳过: %s", file)
                result.skip_count += 1
                continue

            input_file = os.path.join(root, file)

            if output_dir is None:
                target_dir = None
            else:
                rel_path = os.path.relpath(root, input_dir)
                target_dir = os.path.join(output_dir, rel_path)

            try:
                out = convert_single_file(input_file, output_format, target_dir, replace_mode)
                if out:
                    result.success_count += 1
                else:
                    result.fail_count += 1
            except Exception as e:
                logger.error("处理文件失败 %s: %s", file, e)
                result.fail_count += 1

    logger.info(
        "转换完成: 成功 %d 个, 跳过 %d 个, 失败 %d 个",
        result.success_count, result.skip_count, result.fail_count,
    )
    return result
