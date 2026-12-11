from __future__ import annotations

import re
from pathlib import Path

from app.schemas import TranscriptSection


TIMESTAMP_SPEAKER_RE = re.compile(r"^\[(?P<ts>[\d:]+)\]\s*(?P<speaker>[^:]+):\s*(?P<body>.+)$")


def split_transcript_into_sections(transcript: str, max_lines_per_section: int = 5) -> list[TranscriptSection]:
    """
    Staged transcript splitter:
    Preserves speaker names and timestamps when available and splits long transcripts
    into manageable sections for map-reduce extraction.
    """
    raw_lines = [ln.strip() for ln in transcript.splitlines() if ln.strip()]
    if not raw_lines:
        return []

    sections: list[TranscriptSection] = []
    chunk_lines: list[str] = []
    speakers: list[str] = []
    start_ts = ""
    end_ts = ""

    for line in raw_lines:
        match = TIMESTAMP_SPEAKER_RE.match(line)
        if match:
            ts = match.group("ts").strip()
            speaker = match.group("speaker").strip()
            if not start_ts:
                start_ts = ts
            end_ts = ts
            if speaker not in speakers:
                speakers.append(speaker)

        chunk_lines.append(line)
        if len(chunk_lines) >= max_lines_per_section:
            sections.append(
                TranscriptSection(
                    section_index=len(sections) + 1,
                    speaker_list=speakers,
                    start_timestamp=start_ts or f"part-{len(sections) + 1}",
                    end_timestamp=end_ts or f"part-{len(sections) + 1}",
                    text="\n".join(chunk_lines),
                )
            )
            chunk_lines = []
            speakers = []
            start_ts = ""
            end_ts = ""

    if chunk_lines:
        sections.append(
            TranscriptSection(
                section_index=len(sections) + 1,
                speaker_list=speakers,
                start_timestamp=start_ts or f"part-{len(sections) + 1}",
                end_timestamp=end_ts or f"part-{len(sections) + 1}",
                text="\n".join(chunk_lines),
            )
        )
    return sections


def load_sample_transcripts() -> dict[str, str]:
    folder = Path(__file__).resolve().parent
    return {
        p.stem: p.read_text(encoding="utf-8")
        for p in sorted(folder.glob("*.txt"))
    }
