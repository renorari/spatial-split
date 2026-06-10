"""Spatial Video Splitter - Extract left/right views from iPhone Spatial Video (MV-HEVC)."""

from .core import (
    detect_ffmpeg,
    get_spatial_views_info,
    split_spatial_video,
    SpatialVideoError,
)

__all__ = [
    "detect_ffmpeg",
    "get_spatial_views_info",
    "split_spatial_video",
    "SpatialVideoError",
]

__version__ = "0.1.0"
