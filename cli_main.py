# -*- coding: utf-8 -*-
"""
QQ 音乐下载辅助工具 - CLI 入口
仅负责参数解析与命令分发，具体功能由 func 包提供。
"""
import argparse
import logging
import os
import sys

from func.clean_dirs import delete_empty_directories
from func.clean_lrc import delete_empty_lrc_files
from func.config import SUPPORTED_OUTPUT_FORMATS
from func.convert import convert_single_file, convert_directory
from func.decrypt import decrypt_with_replace
from func.dedup import delete_duplicate_songs
from func.scanner import list_download_songs
from func.utils import check_ffmpeg, normalize_extensions


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


# ==================== 命令处理函数 ====================

def cmd_list(args: argparse.Namespace) -> None:
    """列出歌曲"""
    extensions = None
    if args.extensions:
        extensions = [e.strip() for e in args.extensions.split(",")]
    list_download_songs(args.directory, extensions)


def cmd_decrypt(args: argparse.Namespace) -> None:
    """解密命令"""
    if not args.input:
        logging.error("请指定输入目录 (-i)，或使用 'list' 命令列出歌曲")
        sys.exit(1)

    replace_mode = args.replace

    if not args.output:
        decrypt_with_replace(
            args.input, output_dir=None,
            output_format=args.format, replace_mode=replace_mode,
        )
    else:
        if replace_mode:
            logging.warning("⚠️  同时指定了 --replace 和 -o，将在输出后删除源文件")
        decrypt_with_replace(
            args.input, args.output,
            output_format=args.format, replace_mode=replace_mode,
        )


def cmd_convert(args: argparse.Namespace) -> None:
    """格式转换命令"""
    if args.format.lower() not in SUPPORTED_OUTPUT_FORMATS:
        logging.error("不支持的输出格式: %s", args.format)
        logging.info("支持的格式: %s", ", ".join(SUPPORTED_OUTPUT_FORMATS))
        sys.exit(1)

    if not check_ffmpeg():
        logging.error("ffmpeg 未安装或不在系统 PATH 中")
        logging.info("下载地址: https://ffmpeg.org/download.html")
        sys.exit(1)

    replace_mode = args.replace

    if os.path.isfile(args.input):
        input_ext = os.path.splitext(args.input)[1].lower().lstrip(".")
        if input_ext == args.format.lower():
            print(f"\n⏭️  文件已是目标格式 ({args.format.upper()})，无需转换: {args.input}")
            sys.exit(0)
        result = convert_single_file(args.input, args.format, args.output, replace_mode)
        if result:
            print(f"\n✅ 转换成功: {result}")
        else:
            print("\n❌ 转换失败")
            sys.exit(1)

    elif os.path.isdir(args.input):
        op_result = convert_directory(args.input, args.output, args.format, replace_mode)
        print(f"\n{'=' * 50}")
        print("转换完成统计:")
        print(f"  成功: {op_result.success_count} 个文件")
        print(f"  跳过: {op_result.skip_count} 个文件（已是目标格式）")
        print(f"  失败: {op_result.fail_count} 个文件")
        print(f"{'=' * 50}")
        sys.exit(0 if op_result.fail_count == 0 else 1)

    else:
        logging.error("输入路径不存在: %s", args.input)
        sys.exit(1)


def cmd_clean_lrc(args: argparse.Namespace) -> None:
    """清理空歌词"""
    if not args.directory:
        logging.error("目录路径不能为空")
        sys.exit(1)
    print(f"\n即将扫描目录: {args.directory}")
    if not args.yes:
        confirm = input("确认继续? (y/n): ").strip().lower()
        if confirm != "y":
            print("操作已取消")
            sys.exit(0)
    delete_empty_lrc_files(args.directory)


def cmd_clean_dirs(args: argparse.Namespace) -> None:
    """清理空文件夹"""
    if not args.directory:
        logging.error("目录路径不能为空")
        sys.exit(1)
    print(f"\n即将扫描目录: {args.directory}")
    if args.dry_run:
        print("[预览模式] 只列出空文件夹，不删除")
    if not args.yes and not args.dry_run:
        confirm = input("确认继续? (y/n): ").strip().lower()
        if confirm != "y":
            print("操作已取消")
            sys.exit(0)
    delete_empty_directories(args.directory, dry_run=args.dry_run)


def cmd_dedup(args: argparse.Namespace) -> None:
    """删除重复歌曲"""
    if not args.directory:
        logging.error("目录路径不能为空")
        sys.exit(1)

    extensions = None
    if args.extensions:
        extensions = normalize_extensions(
            [e.strip() for e in args.extensions.split(",")]
        )

    print(f"\n即将扫描目录: {args.directory}")
    if args.dry_run:
        print("[预览模式] 只列出重复文件，不删除")
    elif args.yes:
        print("[自动模式] 仅删除同目录下文件名较长的重复文件")
    else:
        print("[手动模式] 每组重复将提示您选择删除")

    if not args.dry_run:
        confirm = input("确认继续? (y/n): ").strip().lower()
        if confirm != "y":
            print("操作已取消")
            sys.exit(0)

    delete_duplicate_songs(
        args.directory, extensions,
        dry_run=args.dry_run, auto_delete=args.yes,
    )


# ==================== 参数解析 ====================

def build_parser() -> argparse.ArgumentParser:
    """构建 CLI 参数解析器。"""
    parser = argparse.ArgumentParser(
        description="QQ 音乐下载辅助工具 - 集成解密、格式转换、歌词清理、空目录清理、重复歌曲清理等功能",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
可用命令:
  decrypt       解密 QQ 音乐加密文件 (.mflac/.mgg)
  list          列出歌曲文件（支持目录和扩展名筛选）
  convert       音频格式转换（需要 ffmpeg）
  clean-lrc     批量删除空歌词文件
  clean-dirs    批量删除空文件夹
  dedup         批量删除重复歌曲（基于内容哈希）

示例用法:
  python cli_main.py list
  python cli_main.py decrypt -i ./encrypted --replace
  python cli_main.py convert -i ./flac -f mp3 -o ./mp3
  python cli_main.py clean-lrc ./lyrics -y
  python cli_main.py clean-dirs ./music --dry-run
  python cli_main.py dedup ./music -y
""",
    )
    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # list
    p_list = subparsers.add_parser("list", help="列出歌曲文件")
    p_list.add_argument("directory", nargs="?", default=None, help="扫描目录")
    p_list.add_argument("-e", "--extensions", default=None, help="扩展名筛选，逗号分隔")

    # decrypt
    p_dec = subparsers.add_parser("decrypt", help="解密 QQ 音乐加密文件")
    p_dec.add_argument("-i", "--input", help="输入目录")
    p_dec.add_argument("-o", "--output", default=None, help="输出目录")
    p_dec.add_argument("-f", "--format", default=None, help="输出格式")
    p_dec.add_argument("--replace", action="store_true", help="替换模式")

    # convert
    p_conv = subparsers.add_parser("convert", help="音频格式转换")
    p_conv.add_argument("-i", "--input", required=True, help="输入文件或目录")
    p_conv.add_argument("-o", "--output", default=None, help="输出目录")
    p_conv.add_argument("-f", "--format", default="mp3", help="输出格式")
    p_conv.add_argument("--replace", action="store_true", help="替换模式")

    # clean-lrc
    p_lrc = subparsers.add_parser("clean-lrc", help="批量删除空歌词文件")
    p_lrc.add_argument("directory", nargs="?", default=None, help="扫描目录")
    p_lrc.add_argument("-y", "--yes", action="store_true", help="自动确认")

    # clean-dirs
    p_dirs = subparsers.add_parser("clean-dirs", help="批量删除空文件夹")
    p_dirs.add_argument("directory", nargs="?", default=None, help="扫描目录")
    p_dirs.add_argument("-y", "--yes", action="store_true", help="自动确认")
    p_dirs.add_argument("--dry-run", action="store_true", help="预览模式")

    # dedup
    p_dedup = subparsers.add_parser("dedup", help="批量删除重复歌曲")
    p_dedup.add_argument("directory", nargs="?", default=None, help="扫描目录")
    p_dedup.add_argument("-e", "--extensions", default=None, help="扩展名筛选")
    p_dedup.add_argument("-y", "--yes", action="store_true", help="自动模式")
    p_dedup.add_argument("--dry-run", action="store_true", help="预览模式")

    return parser


# ==================== 主入口 ====================

COMMAND_HANDLERS = {
    "list": cmd_list,
    "decrypt": cmd_decrypt,
    "convert": cmd_convert,
    "clean-lrc": cmd_clean_lrc,
    "clean-dirs": cmd_clean_dirs,
    "dedup": cmd_dedup,
}


def main() -> None:
    _setup_logging()
    parser = build_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    handler = COMMAND_HANDLERS.get(args.command)
    if handler:
        handler(args)
    else:
        logging.error("未知命令: %s", args.command)
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()