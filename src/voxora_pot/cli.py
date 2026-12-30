"""PotPlayer-compatible local file mode. No network service is required."""

import argparse
import sys
from contextlib import redirect_stdout
from pathlib import Path

from voxora_core import write_srt
from voxora_core.cli import add_model_args, build_pipeline
from voxora_core.models import selected_paths

from .protocol import emit


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="voxora-pot",
        description="Translate local media and emit PotPlayer timed text on stdout.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "media", type=Path, help="media or decoded temporary audio file"
    )
    parser.add_argument(
        "--bilingual", action="store_true", help="include the source text"
    )
    add_model_args(parser)

    group = parser.add_argument_group("PotPlayer external engine arguments")
    group.add_argument("--language", help="source language name or code")
    group.add_argument(
        "--output_dir", type=Path, help="also write <media stem>.srt here"
    )
    group.add_argument("--output_format", choices=["srt"])
    # PotPlayer supplies the original engine's model settings. Never use those
    # paths for Voxora weights or infer CUDA availability from a precision hint.
    for flag in ("--model", "--model_dir", "--compute_type"):
        group.add_argument(flag, help="accepted for compatibility, ignored")
    group.add_argument(
        "--beep_off", action="store_true", help="accepted; always silent"
    )
    args = parser.parse_args(argv)
    if not args.media.is_file():
        parser.error(f"input file does not exist: {args.media}")
    if args.language:
        value = args.language.lower()
        aliases = {"japanese": "ja", "english": "en", "chinese": "zh", "korean": "ko"}
        source = aliases.get(value, value)
        if args.source != "auto" and args.source != source:
            parser.error("--language and --source disagree")
        args.source = source
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    output = sys.stdout.buffer
    # Keep incidental Python prints from inference libraries off the protocol pipe.
    with redirect_stdout(sys.stderr):
        try:
            # Read only. Downloading or prompting here would stall the player.
            if args.asr is None or args.mt is None:
                asr, mt = selected_paths("pot")
                args.asr = args.asr or asr
                args.mt = args.mt or mt
            pipeline = build_pipeline(args)
            cues = emit(pipeline.transcribe(args.media), output, args.bilingual)
            if args.output_dir is not None:
                path = args.output_dir / args.media.with_suffix(".srt").name
                write_srt(cues, path, bilingual=args.bilingual)
            else:
                for _ in cues:
                    pass
        except BrokenPipeError:
            # Closing the player cancels the request.
            return 1
        except (OSError, ValueError, RuntimeError) as error:
            print(f"voxora-pot: {error}", file=sys.stderr)
            return 1
    return 0
