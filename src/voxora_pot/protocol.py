"""The line-oriented timestamp format read by PotPlayer's external engine slot."""

from codecs import BOM_UTF8
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING, BinaryIO

if TYPE_CHECKING:
    from voxora_core import Cue


def timestamp(ms: int) -> str:
    seconds, millis = divmod(ms, 1000)
    minutes, secs = divmod(seconds, 60)
    hours, mins = divmod(minutes, 60)
    prefix = f"{hours:02}:" if hours else ""
    return f"{prefix}{mins:02}:{secs:02}.{millis:03}"


def emit(cues: Iterable["Cue"], output: BinaryIO, bilingual: bool) -> Iterator["Cue"]:
    """Flush one line per cue and pass the original on to the optional SRT writer."""
    for index, cue in enumerate(cues):
        if not index:
            output.write(BOM_UTF8 + b"\r\n")
        text = cue.target_text
        if bilingual and cue.source_text and cue.source_text != text:
            text = f"{cue.source_text} / {text}"
        # Preserve exactly one protocol record per cue, including multiline translations.
        text = " ".join(text.splitlines())
        line = f"[{timestamp(cue.start_ms)} --> {timestamp(cue.end_ms)}] {text}\r\n"
        output.write(line.encode("utf-8"))
        output.flush()
        yield cue
