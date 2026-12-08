import io
import unittest
from types import SimpleNamespace

from voxora_pot.protocol import emit, timestamp


class ProtocolTests(unittest.TestCase):
    def test_boundaries(self):
        self.assertEqual(timestamp(0), "00:00.000")
        self.assertEqual(timestamp(59_999), "00:59.999")
        self.assertEqual(timestamp(3_600_001), "01:00:00.001")

    def test_no_audio_no_protocol(self):
        wire = io.BytesIO()
        self.assertEqual(list(emit([], wire, False)), [])
        self.assertEqual(wire.getvalue(), b"")

    def test_flush_before_next_segment_and_bom_once(self):
        class Output(io.BytesIO):
            count = 0

            def flush(self):
                self.count += 1
                super().flush()

        out = Output()
        first = SimpleNamespace(
            start_ms=5, end_ms=100, source_text="", target_text="甲\r\n乙"
        )
        second = SimpleNamespace(
            start_ms=3_599_999, end_ms=3_600_111, source_text="Yes!", target_text="好！"
        )

        def cues():
            yield first
            self.assertEqual(out.count, 1)
            yield second

        self.assertEqual(list(emit(cues(), out, True)), [first, second])
        self.assertEqual(out.count, 2)
        self.assertEqual(
            out.getvalue(),
            (
                "\ufeff\r\n[00:00.005 --> 00:00.100] 甲 乙\r\n"
                "[59:59.999 --> 01:00:00.111] Yes! / 好！\r\n"
            ).encode(),
        )
