"""Modul Pelatih AI ('drives with you'): lap acuan, deteksi tikungan, metrik, dan aba-aba."""

from app.coach.corners import CornerDefinition, detect_corners
from app.coach.cues import CoachCue, CoachEngine, build_cue_text
from app.coach.metrics import (
    CornerMetrics,
    analyze_corner,
    analyze_lap_corners,
    summarize_worst_corners,
)
from app.coach.reference import ReferenceLap, build_ideal_trace, resolve_reference_lap

__all__ = [
    "CoachCue",
    "CoachEngine",
    "CornerDefinition",
    "CornerMetrics",
    "ReferenceLap",
    "analyze_corner",
    "analyze_lap_corners",
    "build_cue_text",
    "build_ideal_trace",
    "detect_corners",
    "resolve_reference_lap",
    "summarize_worst_corners",
]
