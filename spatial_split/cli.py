"""Command-line interface for spatial-split."""

import argparse
import sys
from pathlib import Path

from . import __version__
from .core import (
    SpatialVideoError,
    create_side_by_side,
    detect_ffmpeg,
    get_spatial_views_info,
    split_spatial_video,
)


def main(argv: list[str] | None = None) -> int:
    """Entry point for the CLI."""
    parser = argparse.ArgumentParser(
        prog="spatial-split",
        description="Split iPhone Spatial Video (MV-HEVC) into left/right views.",
    )
    parser.add_argument("input", type=Path, help="Input MV-HEVC video file.")
    parser.add_argument(
        "-V", "--version", action="version", version=f"%(prog)s {__version__}"
    )

    # Output options
    out_group = parser.add_argument_group("output options")
    out_group.add_argument(
        "--left", "-l", type=Path, metavar="PATH", help="Output path for left eye."
    )
    out_group.add_argument(
        "--right", "-r", type=Path, metavar="PATH", help="Output path for right eye."
    )
    out_group.add_argument(
        "--sbs", "-s", type=Path, metavar="PATH",
        help="Output side-by-side video (left|right).",
    )
    out_group.add_argument(
        "--full-sbs", action="store_true",
        help="When used with --sbs, keep full width per eye (doubles total width).",
    )
    out_group.add_argument(
        "--output-dir", "-o", type=Path, metavar="DIR",
        help="Directory for default output names.",
    )

    # Encoding options
    enc_group = parser.add_argument_group("encoding options")
    enc_group.add_argument(
        "--codec", "-c", default="libx264", metavar="CODEC",
        help="Video codec for re-encoded outputs (default: libx264). "
             "Use 'copy' to avoid re-encoding individual eye outputs.",
    )
    enc_group.add_argument(
        "--preset", default="fast", metavar="PRESET",
        help="Encoding preset (default: fast).",
    )
    enc_group.add_argument(
        "--crf", type=int, metavar="N",
        help="CRF quality value (e.g. 18 for high quality).",
    )
    enc_group.add_argument(
        "--no-audio", action="store_true", help="Exclude audio from outputs.")
    enc_group.add_argument(
        "--ffmpeg-arg", action="append", default=[], metavar="ARG",
        help="Extra argument(s) to pass to ffmpeg (can be used multiple times).",
    )

    # Info
    parser.add_argument(
        "--info", action="store_true",
        help="Print spatial video info and exit.",
    )

    args = parser.parse_args(argv)

    # Validate ffmpeg early
    try:
        detect_ffmpeg()
    except SpatialVideoError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.info:
        try:
            info = get_spatial_views_info(args.input)
            print(f"File: {args.input}")
            print(f"Duration: {info.duration:.3f}s")
            print(f"Resolution: {info.width}x{info.height}")
            print(f"Codec: {info.codec}")
            print(f"Views ({len(info.views)}):")
            for v in info.views:
                print(f"  view_id={v.view_id}  position={v.position}  eye={v.eye}")
        except SpatialVideoError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        return 0

    if not args.input.exists():
        print(f"Error: file not found: {args.input}", file=sys.stderr)
        return 1

    # Resolve defaults
    output_dir = args.output_dir or args.input.parent
    left_out = args.left or (output_dir / f"{args.input.stem}_left.mp4")
    right_out = args.right or (output_dir / f"{args.input.stem}_right.mp4")
    sbs_out = args.sbs or (
        (output_dir / f"{args.input.stem}_sbs.mp4") if args.sbs is None and not (args.left or args.right) else None
    )

    # If no explicit outputs, default to left+right+sbs
    do_left_right = bool(args.left or args.right or not args.sbs)
    do_sbs = bool(args.sbs) or not (args.left or args.right)

    audio = not args.no_audio
    codec = args.codec if args.codec != "copy" else None
    extra = args.ffmpeg_arg

    try:
        if do_left_right:
            results = split_spatial_video(
                args.input,
                left_output=left_out,
                right_output=right_out,
                audio=audio,
                codec=codec,
                preset=args.preset,
                crf=args.crf,
                extra_args=extra,
            )
            for eye, path in results.items():
                print(f"{eye}: {path}")

        if do_sbs and sbs_out:
            # Side-by-side always requires re-encoding
            sbs_path = create_side_by_side(
                args.input,
                output_path=sbs_out,
                audio=audio,
                half_width=not args.full_sbs,
                codec=args.codec if args.codec != "copy" else "libx264",
                preset=args.preset,
                crf=args.crf,
                extra_args=extra,
            )
            print(f"sbs: {sbs_path}")
    except SpatialVideoError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
