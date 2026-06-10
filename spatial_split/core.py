"""Core library for splitting spatial videos."""

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


class SpatialVideoError(Exception):
    """Base exception for spatial video operations."""


@dataclass(frozen=True)
class ViewInfo:
    """Information about a single view in a spatial video."""

    view_id: int
    position: int
    eye: str  # "left" or "right"


@dataclass(frozen=True)
class SpatialInfo:
    """Information about spatial video views."""

    views: list[ViewInfo]
    width: int
    height: int
    codec: str
    duration: float


def detect_ffmpeg() -> tuple[str, str]:
    """Detect ffmpeg and ffprobe executables.

    Returns:
        Tuple of (ffmpeg_path, ffprobe_path).

    Raises:
        SpatialVideoError: if ffmpeg or ffprobe is not found.
    """
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg:
        raise SpatialVideoError("ffmpeg not found. Please install ffmpeg.")
    if not ffprobe:
        raise SpatialVideoError("ffprobe not found. Please install ffmpeg.")
    return ffmpeg, ffprobe


def _run_ffprobe(path: str | Path) -> dict:
    """Run ffprobe and return JSON output."""
    _, ffprobe = detect_ffmpeg()
    cmd = [
        ffprobe,
        "-v", "quiet",
        "-print_format", "json",
        "-show_streams",
        str(path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise SpatialVideoError(f"ffprobe failed: {result.stderr}")
    return json.loads(result.stdout)


def get_spatial_views_info(path: str | Path) -> SpatialInfo:
    """Analyze a video file and return spatial view information.

    Args:
        path: Path to the video file.

    Returns:
        SpatialInfo with view mapping (left/right).

    Raises:
        SpatialVideoError: if the file is not a valid spatial video.
    """
    data = _run_ffprobe(path)
    streams = data.get("streams", [])
    video_stream = None
    for s in streams:
        if s.get("codec_type") == "video":
            video_stream = s
            break

    if not video_stream:
        raise SpatialVideoError("No video stream found.")

    view_ids_str = video_stream.get("view_ids_available")
    view_pos_str = video_stream.get("view_pos_available")

    if not view_ids_str or not view_pos_str:
        # Check if multilayer flag is set (fallback)
        if not video_stream.get("disposition", {}).get("multilayer"):
            raise SpatialVideoError(
                "This does not appear to be a multi-view (MV-HEVC) spatial video."
            )
        raise SpatialVideoError(
            "Cannot determine view IDs or positions from this video."
        )

    view_ids = [int(x) for x in view_ids_str.split(",")]
    view_positions = [int(x) for x in view_pos_str.split(",")]

    # AVStereo3DView enum: 1 = LEFT, 2 = RIGHT
    EYE_MAP = {1: "left", 2: "right"}

    views = []
    for vid, pos in zip(view_ids, view_positions):
        eye = EYE_MAP.get(pos)
        if not eye:
            raise SpatialVideoError(f"Unknown view position {pos}.")
        views.append(ViewInfo(view_id=vid, position=pos, eye=eye))

    return SpatialInfo(
        views=views,
        width=video_stream.get("width", 0),
        height=video_stream.get("height", 0),
        codec=video_stream.get("codec_name", "unknown"),
        duration=float(data.get("format", {}).get("duration", 0.0)),
    )


def split_spatial_video(
    input_path: str | Path,
    *,
    left_output: Optional[str | Path] = None,
    right_output: Optional[str | Path] = None,
    audio: bool = True,
    codec: Optional[str] = None,
    preset: str = "fast",
    crf: Optional[int] = None,
    extra_args: Optional[list[str]] = None,
) -> dict[str, Path]:
    """Split a spatial video into left and right eye videos.

    Args:
        input_path: Path to the MV-HEVC spatial video.
        left_output: Output path for the left eye video. Defaults to
                     ``{stem}_left.mp4`` next to the input.
        right_output: Output path for the right eye video. Defaults to
                      ``{stem}_right.mp4`` next to the input.
        audio: Whether to include audio in the output.
        codec: Video codec (e.g. ``libx264``, ``hevc_videotoolbox``).
               ``None`` means ``copy`` (no re-encode). Use ``libx264`` for
               maximum compatibility.
        preset: Encoding preset when re-encoding (default ``fast``).
        crf: CRF value when re-encoding with libx264/libx265 (default ``None``).
        extra_args: Extra arguments passed to ffmpeg.

    Returns:
        Dictionary mapping ``"left"`` and ``"right"`` to output paths.
    """
    input_path = Path(input_path)
    if not input_path.exists():
        raise SpatialVideoError(f"Input file not found: {input_path}")

    info = get_spatial_views_info(input_path)
    if len(info.views) != 2:
        raise SpatialVideoError(
            f"Expected exactly 2 views, found {len(info.views)}."
        )

    view_map = {v.eye: v.view_id for v in info.views}

    # Default output paths
    stem = input_path.stem
    parent = input_path.parent
    left_output = Path(left_output) if left_output else parent / f"{stem}_left.mp4"
    right_output = Path(right_output) if right_output else parent / f"{stem}_right.mp4"
    left_output.parent.mkdir(parents=True, exist_ok=True)
    right_output.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg, _ = detect_ffmpeg()
    extra = extra_args or []

    results: dict[str, Path] = {}

    for eye, view_id in view_map.items():
        out_path = left_output if eye == "left" else right_output
        cmd = [ffmpeg, "-y"]

        # Decoder options must come before -i
        cmd += ["-view_ids", str(view_id), "-c:v", "hevc", "-i", str(input_path)]

        # Map only video (and optionally audio)
        cmd += ["-map", "0:v:0"]
        if audio:
            cmd += ["-map", "0:a:0?"]

        # Video encoding
        if codec:
            cmd += ["-c:v", codec]
            if preset:
                cmd += ["-preset", preset]
            if crf is not None:
                cmd += ["-crf", str(crf)]
        else:
            cmd += ["-c:v", "copy"]

        # Audio encoding
        if audio:
            cmd += ["-c:a", "copy"]

        cmd += extra
        cmd += [str(out_path)]

        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise SpatialVideoError(
                f"ffmpeg failed for {eye} eye (view_id={view_id}):\n{result.stderr}"
            )

        results[eye] = out_path

    return results


def create_side_by_side(
    input_path: str | Path,
    *,
    output_path: Optional[str | Path] = None,
    audio: bool = True,
    half_width: bool = True,
    codec: str = "libx264",
    preset: str = "fast",
    crf: Optional[int] = None,
    extra_args: Optional[list[str]] = None,
) -> Path:
    """Create a side-by-side video from a spatial video.

    Uses ffmpeg ``filter_complex`` to decode each view and stack them
    horizontally.  Left eye is placed on the left, right eye on the right.

    Args:
        input_path: Path to the MV-HEVC spatial video.
        output_path: Output path. Defaults to ``{stem}_sbs.mp4``.
        audio: Whether to include audio.
        half_width: If ``True`` (default), each eye is scaled to half width
                    before stacking so the final resolution equals the
                    original width×height.  If ``False``, the final width
                    is doubled (original width×2).
        codec: Video codec (default ``libx264``).
        preset: Encoding preset (default ``fast``).
        crf: CRF value (default ``None``).
        extra_args: Extra arguments passed to ffmpeg.

    Returns:
        Path to the generated side-by-side video.
    """
    input_path = Path(input_path)
    if not input_path.exists():
        raise SpatialVideoError(f"Input file not found: {input_path}")

    info = get_spatial_views_info(input_path)
    if len(info.views) != 2:
        raise SpatialVideoError(
            f"Expected exactly 2 views, found {len(info.views)}."
        )

    view_map = {v.eye: v.view_id for v in info.views}
    left_id = view_map["left"]
    right_id = view_map["right"]

    stem = input_path.stem
    parent = input_path.parent
    output_path = (
        Path(output_path) if output_path else parent / f"{stem}_sbs.mp4"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)

    ffmpeg, _ = detect_ffmpeg()
    extra = extra_args or []

    # Build filter_complex
    if half_width:
        # Scale each eye to half width, then stack
        filter_str = (
            f"[0:v]scale=iw/2:ih[left];"
            f"[1:v]scale=iw/2:ih[right];"
            f"[left][right]hstack=inputs=2[v]"
        )
    else:
        filter_str = "[0:v][1:v]hstack=inputs=2[v]"

    cmd = [ffmpeg, "-y"]

    # Two inputs with different view_ids
    cmd += [
        "-view_ids", str(left_id), "-c:v", "hevc",
        "-i", str(input_path),
        "-view_ids", str(right_id), "-c:v", "hevc",
        "-i", str(input_path),
    ]

    cmd += ["-filter_complex", filter_str]

    # Map filtered video
    cmd += ["-map", "[v]"]

    # Map audio from the first input
    if audio:
        cmd += ["-map", "0:a:0?"]
        cmd += ["-c:a", "copy"]

    # Video encoding
    cmd += ["-c:v", codec]
    if preset:
        cmd += ["-preset", preset]
    if crf is not None:
        cmd += ["-crf", str(crf)]

    cmd += extra
    cmd += [str(output_path)]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise SpatialVideoError(
            f"ffmpeg failed for side-by-side:\n{result.stderr}"
        )

    return output_path
