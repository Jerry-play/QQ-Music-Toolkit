# -*- coding: utf-8 -*-
"""
QQ 音乐加密文件解密模块（基于 Frida）
"""
import hashlib
import logging
import os
import shutil
import tempfile
import time
from typing import Iterable, Optional

try:
    import frida
except ImportError:
    frida = None

from .config import (
    ENCRYPTED_EXTENSIONS,
    FRIDA_SCRIPT_PATH,
    FRIDA_TARGET_PROCESS,
    FRIDA_LOAD_TIMEOUT_SECONDS,
    FRIDA_LOAD_POLL_INTERVAL,
    SUPPORTED_OUTPUT_FORMATS,
    DecryptConfig,
    OperationResult,
)
from .utils import check_ffmpeg, ensure_dir
from .convert import convert_with_ffmpeg

logger = logging.getLogger(__name__)


def _load_frida_script(session) -> tuple:
    """
    加载 Frida 脚本并等待初始化完成。

    Returns:
        (script, success: bool)
    """
    script_loaded = False
    script_error = None

    try:
        with open(FRIDA_SCRIPT_PATH, "r", encoding="utf-8") as f:
            script = session.create_script(f.read())

        def on_message(message, data):
            nonlocal script_error
            if message["type"] == "log":
                logger.info("[Frida] %s", message["payload"])
            elif message["type"] == "error":
                error_msg = message.get("stack", message.get("description", "Unknown"))
                logger.error("[Frida Error] %s", error_msg)
                script_error = error_msg

        script.on("message", on_message)
        script.load()

        max_polls = int(FRIDA_LOAD_TIMEOUT_SECONDS / FRIDA_LOAD_POLL_INTERVAL)
        for _ in range(max_polls):
            time.sleep(FRIDA_LOAD_POLL_INTERVAL)
            if script_error:
                logger.error("脚本初始化失败，退出")
                return script, False
            try:
                if hasattr(script, "exports_sync") and hasattr(script.exports_sync, "decrypt"):
                    script_loaded = True
                    logger.info("Frida 脚本加载成功，decrypt 方法可用")
                    break
            except Exception as e:
                logger.debug("等待 exports: %s", e)
                continue

        if not script_loaded:
            logger.error("脚本初始化超时或失败")
            if script_error:
                logger.error("错误信息: %s", script_error)
            return script, False

        return script, True

    except Exception as e:
        logger.error("加载 Frida 脚本失败: %s", e)
        import traceback
        traceback.print_exc()
        return None, False


def _determine_output_ext(ext: str, output_format: Optional[str]) -> tuple[str, str]:
    """
    根据源扩展名和目标格式，确定中间解密扩展名和最终输出扩展名。

    Returns:
        (temp_ext, output_ext)
    """
    temp_ext = ext.lower().replace("mflac", "flac").replace("mgg", "ogg")
    if output_format:
        output_ext = f".{output_format.lower()}"
    else:
        output_ext = temp_ext
    return temp_ext, output_ext


def run_decrypt(config: DecryptConfig) -> OperationResult:
    """
    执行解密操作（核心流程）。

    Args:
        config: 解密配置

    Returns:
        OperationResult 操作结果
    """
    if not os.path.exists(config.input_dir):
        message = f"输入目录不存在: {config.input_dir}"
        logger.error(message)
        return OperationResult(fail_count=1, details=[message])

    if not os.path.isdir(config.input_dir):
        message = f"输入路径不是目录: {config.input_dir}"
        logger.error(message)
        return OperationResult(fail_count=1, details=[message])

    input_dir = os.path.abspath(config.input_dir)
    encrypted_files = []
    for root, _, files in os.walk(input_dir):
        for file_name in files:
            if os.path.splitext(file_name)[1].lower() in ENCRYPTED_EXTENSIONS:
                encrypted_files.append(os.path.join(root, file_name))

    if not encrypted_files:
        message = f"未找到 .mflac 或 .mgg 文件: {input_dir}"
        logger.warning(message)
        return OperationResult(details=[message])

    return run_decrypt_files(
        encrypted_files,
        output_dir=config.output_dir,
        output_format=config.output_format,
        replace_mode=config.replace_mode,
    )


def run_decrypt_files(
    input_files: Iterable[str | os.PathLike[str]],
    output_dir: Optional[str] = None,
    output_format: Optional[str] = None,
    replace_mode: bool = False,
) -> OperationResult:
    """解密指定的一个或多个文件。

    GUI 可直接传入文件选择对话框返回的路径；原有目录式 CLI 则由
    :func:`run_decrypt` 扫描目录后调用本函数。目标文件已存在时始终跳过，
    不会覆盖用户文件。

    Args:
        input_files: .mflac/.mgg 文件路径的可迭代对象。
        output_dir: 输出目录；None 表示各源文件所在目录。
        output_format: 可选的转换后格式。
        replace_mode: 成功后是否删除源文件。
    """
    result = OperationResult()
    valid_files = []
    seen_paths = set()

    for input_file in input_files:
        path = os.path.abspath(os.fspath(input_file))
        path_key = os.path.normcase(path)
        if path_key in seen_paths:
            message = f"重复选择，已跳过: {path}"
            logger.warning(message)
            result.skip_count += 1
            result.details.append(message)
            continue
        seen_paths.add(path_key)

        if not os.path.isfile(path):
            message = f"输入文件不存在或不是文件: {path}"
            logger.error(message)
            result.fail_count += 1
            result.details.append(message)
            continue

        ext = os.path.splitext(path)[1].lower()
        if ext not in ENCRYPTED_EXTENSIONS:
            message = f"不支持的文件类型，已跳过: {path}"
            logger.warning(message)
            result.skip_count += 1
            result.details.append(message)
            continue

        valid_files.append(path)

    if not valid_files:
        if not result.details:
            message = "没有可解密的 .mflac 或 .mgg 文件"
            logger.warning(message)
            result.details.append(message)
        return result

    if frida is None:
        message = "未安装 frida 模块，请先运行: pip install -r requirements.txt"
        logger.error(message)
        result.fail_count += 1
        result.details.append(message)
        return result

    output_dir = os.path.abspath(output_dir) if output_dir else None

    if output_format:
        output_format = output_format.lower()
        if output_format not in SUPPORTED_OUTPUT_FORMATS:
            message = f"不支持的输出格式: {output_format}"
            logger.error(message)
            result.fail_count += 1
            result.details.append(message)
            return result

    if output_format and not check_ffmpeg():
        message = "需要 ffmpeg 进行格式转换，但未检测到 ffmpeg"
        logger.error(message)
        logger.info("下载地址: https://ffmpeg.org/download.html")
        result.fail_count += 1
        result.details.append(message)
        return result

    logger.info(
        "解密模式: 文件数=%s, 输出=%s",
        len(valid_files),
        "源文件所在目录" if output_dir is None else output_dir,
    )
    if output_format:
        logger.info("目标格式: %s", output_format.upper())

    if output_dir is not None:
        try:
            ensure_dir(output_dir)
        except OSError as exc:
            message = f"无法创建或访问输出目录 {output_dir}: {exc}"
            logger.error(message)
            result.fail_count += 1
            result.details.append(message)
            return result

    # 附加到 QQ 音乐进程
    try:
        session = frida.attach(FRIDA_TARGET_PROCESS)
    except frida.ProcessNotFoundError:
        message = f"未找到 {FRIDA_TARGET_PROCESS} 进程，请先启动 QQ 音乐并等待其加载完成"
        logger.error(message)
        result.fail_count += 1
        result.details.append(message)
        return result
    except Exception as exc:
        message = f"无法附加到 {FRIDA_TARGET_PROCESS}: {exc}"
        logger.error(message)
        result.fail_count += 1
        result.details.append(message)
        return result

    script, loaded = _load_frida_script(session)
    if not loaded:
        _safe_detach(session)
        message = "Frida 解密脚本加载失败，请检查 QQ 音乐版本是否兼容"
        result.fail_count += 1
        result.details.append(message)
        return result

    temp_dir = None

    try:
        temp_dir = tempfile.mkdtemp(prefix="qqmusic_")
        for src_abs_path in valid_files:
            file_name = os.path.basename(src_abs_path)
            base, ext = os.path.splitext(file_name)
            logger.info("开始解密: %s", src_abs_path)
            temp_ext, output_ext = _determine_output_ext(ext, output_format)

            # 指定输出目录时，所有文件会放在该目录中。
            target_dir = output_dir or os.path.dirname(src_abs_path)
            output_file_path = os.path.join(target_dir, base + output_ext)
            if os.path.exists(output_file_path):
                message = f"目标文件已存在，已跳过且未覆盖: {output_file_path}"
                logger.warning(message)
                result.skip_count += 1
                result.details.append(message)
                continue

            # 使用完整路径生成临时名，避免不同目录的同名文件冲突。
            file_hash = hashlib.md5(src_abs_path.encode("utf-8")).hexdigest()
            temp_src_path = os.path.join(temp_dir, file_hash + ext)
            tmp_output_path = os.path.abspath(
                os.path.join(temp_dir, file_hash + temp_ext)
            )

            try:
                shutil.copyfile(src_abs_path, temp_src_path)
                # 第一步：解密
                script.exports_sync.decrypt(temp_src_path, tmp_output_path)
                if not os.path.isfile(tmp_output_path):
                    raise RuntimeError("解密脚本未生成输出文件")

                # 第二步：格式转换（如需要）
                need_convert = (
                    output_format
                    and output_format.lower() != temp_ext.lstrip(".")
                )

                if need_convert:
                    logger.info("正在进行格式转换: %s -> %s", temp_ext, output_ext)
                    if convert_with_ffmpeg(tmp_output_path, output_file_path, output_format):
                        logger.info("解密并转换成功: %s", output_file_path)
                        _safe_remove(tmp_output_path)
                        result.success_count += 1
                    else:
                        # 转换失败时保留真实格式的解密文件，不会用错误扩展名伪装。
                        fallback_path = os.path.join(target_dir, base + temp_ext)
                        if os.path.exists(fallback_path):
                            raise FileExistsError(
                                f"格式转换失败，且备用目标已存在: {fallback_path}"
                            )
                        shutil.move(tmp_output_path, fallback_path)
                        message = f"格式转换失败，已保留原始解密文件: {fallback_path}"
                        logger.warning(message)
                        result.success_count += 1
                        result.details.append(message)
                else:
                    shutil.move(tmp_output_path, output_file_path)
                    logger.info("解密成功: %s", output_file_path)
                    result.success_count += 1

                # 替换模式：删除源文件
                if replace_mode:
                    _safe_remove(src_abs_path, label="源文件")

            except Exception as exc:
                message = f"解密失败: {src_abs_path} -> {exc}"
                logger.error(message)
                _safe_remove(tmp_output_path)
                result.fail_count += 1
                result.details.append(message)
                continue

    finally:
        _safe_detach(session)
        if temp_dir is not None:
            shutil.rmtree(temp_dir, ignore_errors=True)
        logger.info("所有任务已完成")

    return result


def decrypt_with_replace(
    input_dir: str,
    output_dir: Optional[str] = None,
    output_format: Optional[str] = None,
    replace_mode: bool = False,
) -> OperationResult:
    """
    解密文件（带交互确认的封装入口）。

    Args:
        input_dir: 输入目录
        output_dir: 输出目录，None 则输出到源文件所在目录
        output_format: 输出格式，None 则使用默认格式
        replace_mode: 是否在成功后删除源文件

    Returns:
        OperationResult
    """
    if not os.path.exists(input_dir):
        logger.error("输入目录不存在: %s", input_dir)
        return OperationResult(fail_count=1)

    if output_dir is None:
        logger.info("📁 未指定输出目录，将输出到源文件所在目录")
        if replace_mode:
            logger.info("⚠️  替换模式：解密后将删除原始加密文件")
            confirm = input("确认继续？(y/n): ").strip().lower()
            if confirm != "y":
                logger.info("已取消操作")
                return OperationResult()

    logger.info("开始解密任务")
    logger.info("输入目录: %s", input_dir)
    if output_dir:
        logger.info("输出目录: %s", output_dir)
    else:
        logger.info("输出位置: 源文件所在目录（保持目录结构）")
    if output_format:
        logger.info("目标格式: %s", output_format.upper())

    config = DecryptConfig(
        input_dir=input_dir,
        output_dir=output_dir,
        output_format=output_format,
        replace_mode=replace_mode,
    )
    return run_decrypt(config)


def _safe_remove(path: str, label: str = "临时文件") -> None:
    """安全删除文件，失败仅记录警告。"""
    try:
        if os.path.exists(path):
            os.remove(path)
            logger.info("已删除%s: %s", label, path)
    except Exception as e:
        logger.warning("删除%s失败: %s", label, e)


def _safe_detach(session) -> None:
    """安全断开 Frida 会话，避免清理失败覆盖真正的解密结果。"""
    try:
        session.detach()
    except Exception as exc:
        logger.warning("断开 Frida 会话失败: %s", exc)
