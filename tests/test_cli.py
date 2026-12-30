import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from voxora_pot.cli import main


class BridgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.audio = self.folder / "外语 sample.tmp"
        self.audio.touch()
        self.wire = io.BytesIO()
        self.error = io.StringIO()
        self.output = io.TextIOWrapper(self.wire, encoding="utf-8")
        self.addCleanup(self.output.close)
        self.args = [
            str(self.audio),
            "--model",
            "large-v3",
            "--model_dir",
            "other models",
            "--output_dir",
            str(self.folder),
            "--compute_type",
            "float16",
            "--language",
            "Japanese",
            "--beep_off",
            "--output_format",
            "srt",
            "--asr",
            "local-asr",
            "--mt",
            "local-mt",
        ]

    def invoke(self):
        with redirect_stdout(self.output), redirect_stderr(self.error):
            return main(self.args)

    @patch("voxora_pot.cli.selected_paths")
    @patch("voxora_pot.cli.build_pipeline")
    def test_player_model_flags_do_not_override_saved_selection(self, build, paths):
        self.args = self.args[: self.args.index("--asr")]
        paths.return_value = (self.folder / "whisper-base", self.folder / "mt.gguf")
        with patch.dict(os.environ, clear=True):
            self.assertEqual(self.invoke(), 0)
        paths.assert_called_once_with("pot")
        args = build.call_args.args[0]
        self.assertEqual((args.asr, args.mt), paths.return_value)
        self.assertEqual(self.wire.getvalue(), b"")

    @patch("voxora_pot.cli.selected_paths")
    @patch("voxora_pot.cli.build_pipeline")
    def test_explicit_then_environment_before_managed(self, build, paths):
        self.args = self.args[: self.args.index("--mt")]
        env = {"VOXORA_ASR": "env-asr", "VOXORA_MT": "env-mt"}
        with patch.dict(os.environ, env):
            self.assertEqual(self.invoke(), 0)
        args = build.call_args.args[0]
        self.assertEqual((args.asr, args.mt), (Path("local-asr"), Path("env-mt")))
        paths.assert_not_called()

    @patch("voxora_core.models.install")
    def test_missing_models_do_not_download_or_print_on_protocol(self, install):
        self.args = self.args[: self.args.index("--asr")]
        folder = self.folder / "absent"
        with patch.dict(os.environ, {"VOXORA_MODELS": str(folder)}, clear=True):
            self.assertEqual(self.invoke(), 1)
        self.assertFalse(folder.exists())
        self.assertEqual(self.wire.getvalue(), b"")
        self.assertIn("missing local ASR", self.error.getvalue())
        install.assert_not_called()

    @patch("voxora_pot.cli.build_pipeline")
    def test_bridge_and_srt(self, build):
        def transcribe(path):
            self.assertEqual(path, self.audio)
            print("ASR diagnostic")
            yield SimpleNamespace(
                start_ms=500, end_ms=1750, source_text="こんにちは", target_text="你好"
            )

        build.return_value.transcribe = transcribe
        self.assertEqual(self.invoke(), 0)
        args = build.call_args.args[0]
        self.assertEqual(args.source, "ja")
        self.assertEqual(str(args.asr), "local-asr")
        self.assertIn("ASR diagnostic", self.error.getvalue())
        self.assertEqual(
            self.wire.getvalue(),
            "\ufeff\r\n[00:00.500 --> 00:01.750] 你好\r\n".encode(),
        )
        data = self.audio.with_suffix(".srt").read_text(encoding="utf-8-sig")
        self.assertIn("00:00:00,500 --> 00:00:01,750", data)
        self.assertIn("你好", data)

    @patch("voxora_pot.cli.build_pipeline")
    def test_preserve_existing_srt(self, build):
        dest = self.audio.with_suffix(".srt")
        dest.write_bytes(b"user file")
        self.assertEqual(self.invoke(), 1)
        self.assertEqual(dest.read_bytes(), b"user file")
        self.assertIn("voxora-pot", self.error.getvalue())

    @patch("voxora_pot.cli.build_pipeline", side_effect=RuntimeError("ASR failed"))
    def test_error_only_on_stderr(self, _build):
        self.assertEqual(self.invoke(), 1)
        self.assertIn("ASR failed", self.error.getvalue())
        self.assertEqual(self.wire.getvalue(), b"")

    @patch("voxora_pot.cli.build_pipeline")
    def test_incompatible_args_fail_before_inference(self, build):
        self.args.extend(["--source", "en"])
        with self.assertRaises(SystemExit) as stopped:
            self.invoke()
        self.assertEqual(stopped.exception.code, 2)
        build.assert_not_called()
