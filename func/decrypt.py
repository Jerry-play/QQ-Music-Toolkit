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
from typing import Optional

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
    result = OperationResult()

    # 前置检查
    if frida is None:
        logger.error("未安装 frida 模块，请先运行: pip install frida")
        result.fail_count += 1
        return result

    if not os.path.exists(config.input_dir):
        logger.error("输入目录不存在: %s", config.input_dir)
        result.fail_count += 1
        return result

    input_dir = os.path.abspath(config.input_dir)
    output_dir = os.path.abspath(config.output_dir) if config.output_dir else None

    if config.output_format and not check_ffmpeg():
        logger.error("需要 ffmpeg 进行格式转换，但未检测到 ffmpeg")
        logger.info("下载地址: https://ffmpeg.org/download.html")
        result.fail_count += 1
        return result

    logger.info(
        "解密模式: 输入=%s, 输出=%s",
        input_dir,
        "源文件所在目录" if output_dir is None else output_dir,
    )
    if config.output_format:
        logger.info("目标格式: %s", config.output_format.upper())

    # 附加到 QQ 音乐进程
    try:
        session = frida.attach(FRIDA_TARGET_PROCESS)
    except frida.ProcessNotFoundError:
        logger.error("未找到 %s 进程，请先启动 QQ 音乐", FRIDA_TARGET_PROCESS)
        result.fail_count += 1
        return result

    script, loaded = _load_frida_script(session)
    if not loaded:
        session.detach()
        result.fail_count += 1
        return result

    if output_dir is not None:
        ensure_dir(output_dir)

    temp_dir = tempfile.mkdtemp(prefix="qqmusic_")

    try:
        for root, _, files in os.walk(input_dir):
            for file in files:
                base, ext = os.path.splitext(file)
                if ext.lower() not in ENCRYPTED_EXTENSIONS:
                    continue

                logger.info("开始解密: %s", file)
                src_abs_path = os.path.abspath(os.path.join(root, file))
                temp_ext, output_ext = _determine_output_ext(ext, config.output_format)

                # 确定目标目录
                if output_dir is None or config.replace_mode:
                    target_dir = os.path.dirname(src_abs_path)
                else:
                    target_dir = output_dir

                output_file_path = os.path.join(target_dir, base + output_ext)
                if os.path.exists(output_file_path):
                    logger.info("已存在，跳过: %s", output_file_path)
                    result.skip_count += 1
                    continue

                # 复制到临时目录
                file_hash = hashlib.md5(file.encode()).hexdigest()
                temp_src_path = os.path.join(temp_dir, file_hash + ext)
                shutil.copyfile(src_abs_path, temp_src_path)

                tmp_output_path = os.path.abspath(
                    os.path.join(temp_dir, file_hash + temp_ext)
                )
                os.makedirs(os.path.dirname(tmp_output_path), exist_ok=True)

                try:
                    # 第一步：解密
                    script.exports_sync.decrypt(temp_src_path, tmp_output_path)

                    # 第二步：格式转换（如需要）
                    need_convert = (
                        config.output_format
                        and config.output_format.lower() != temp_ext.lstrip(".")
                    )

                    if need_convert:
                        logger.info("正在进行格式转换: %s -> %s", temp_ext, output_ext)
                        final_output_path = os.path.join(target_dir, base + output_ext)
                        if convert_with_ffmpeg(tmp_output_path, final_output_path, config.output_format):
                            logger.info("解密并转换成功: %s", final_output_path)
                            _safe_remove(tmp_output_path)
                            result.success_count += 1
                        else:
                            logger.error("格式转换失败，保留原始解密文件: %s", tmp_output_path)
                            shutil.move(tmp_output_path, output_file_path)
                            logger.info("解密成功: %s", output_file_path)
                            result.success_count += 1
                    else:
                        shutil.move(tmp_output_path, output_file_path)
                        logger.info("解密成功: %s", output_file_path)
                        result.success_count += 1

                    # 替换模式：删除源文件
                    if config.replace_mode:
                        _safe_remove(src_abs_path, label="源文件")

                except Exception as e:
                    logger.error("解密失败: %s -> %s", file, e)
                    _safe_remove(tmp_output_path)
                    result.fail_count += 1
                    continue

    finally:
        session.detach()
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