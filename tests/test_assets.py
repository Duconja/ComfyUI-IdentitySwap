"""Downloads are simulated. No model files or network access required."""

import hashlib
import io
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import patch

pkg = ModuleType("is_assets_tests")
pkg.__path__ = [str(Path(__file__).resolve().parents[1] / "nodes")]
sys.modules[pkg.__name__] = pkg
from is_assets_tests import assets, quality


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = patch.dict(os.environ, {"RV_OFFLINE": "0", "RV_INSWAPPER": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_verify_reuse_and_cleanup(self):
        key = "ipadapter/ip-adapter-faceid_sdxl.bin"
        stream = io.BytesIO(b"ok")
        stream.headers = {}
        with (
            patch.dict(
                assets.MANIFEST,
                {key: (hashlib.sha256(b"ok").hexdigest(), "https://example.invalid")},
            ),
            patch.object(
                assets.urllib.request, "urlopen", return_value=stream
            ) as request,
        ):
            path = assets.ensure(self.root, key)
            self.assertEqual(path.read_bytes(), b"ok")
            self.assertEqual(assets.ensure(self.root, key), path)
            request.assert_called_once()
            path.unlink()
            bad = io.BytesIO(b"broken")
            bad.headers = {}
            request.return_value = bad
            with self.assertRaisesRegex(RuntimeError, "SHA256 mismatch"):
                assets.ensure(self.root, key)
            self.assertFalse(list(path.parent.iterdir()))

    def test_partial_pack_and_override(self):
        folder = self.root / "insightface/models/buffalo_l"
        folder.mkdir(parents=True)
        (folder / "genderage.onnx").touch()
        with patch.object(assets, "ensure") as ensure:
            assets.buffalo(self.root)
            self.assertEqual(ensure.call_count, 4)
            self.assertFalse(
                any("genderage" in c.args[1] for c in ensure.call_args_list)
            )
            assets.inswapper(self.root)
            ensure.assert_called_with(self.root, "insightface/inswapper_128.onnx")
            custom = self.root / "custom.onnx"
            custom.touch()
            os.environ["RV_INSWAPPER"] = str(custom)
            self.assertEqual(assets.inswapper(self.root), custom)
            self.assertEqual(ensure.call_count, 5)

    def test_offline(self):
        os.environ["RV_OFFLINE"] = "1"
        with patch.object(assets.urllib.request, "urlopen") as request:
            with self.assertRaisesRegex(FileNotFoundError, "RV_OFFLINE"):
                assets.inswapper(self.root)
            self.assertIsNone(quality.Restore(self.root, "Adaptive").net)
            request.assert_not_called()

    def test_selective_restore(self):
        with patch.object(assets, "ensure") as ensure, patch.object(quality, "Network"):
            quality.Restore(self.root, "Off")
            ensure.assert_not_called()
            for choice, name in [
                ("Adaptive", "gfpgan_1.4"),
                ("GPEN 512", "gpen_bfr_512"),
                ("GPEN 1024", "gpen_bfr_1024"),
                ("CodeFormer", "codeformer"),
            ]:
                quality.Restore(self.root, choice)
                ensure.assert_called_once_with(
                    self.root, "facerestore_models/" + name + ".onnx"
                )
                ensure.reset_mock()
            folder = self.root / "face_restore"
            folder.mkdir()
            (folder / "codeformer.onnx").touch()
            quality.Restore(self.root, "Adaptive")
            ensure.assert_not_called()


if __name__ == "__main__":
    unittest.main()
