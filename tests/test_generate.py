"""Offline SDXL node contract tests."""

import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

from aiohttp import web
import torch

ROOT = Path(__file__).resolve().parents[1]


class GenerateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        folder = cls.tmp.name
        stubs = patch.dict(
            sys.modules,
            {
                "comfy.samplers": NS(
                    KSampler=NS(SAMPLERS=["euler"], SCHEDULERS=["sgm_uniform"])
                ),
                "folder_paths": NS(
                    models_dir=folder,
                    get_input_directory=lambda: folder,
                    get_output_directory=lambda: folder,
                ),
                "server": NS(PromptServer=NS(instance=NS(routes=web.RouteTableDef()))),
                "comfy.utils": NS(
                    ProgressBar=lambda count: NS(update_absolute=lambda i: None)
                ),
                "comfy.model_management": NS(
                    throw_exception_if_processing_interrupted=lambda: None
                ),
            },
        )
        stubs.start()
        cls.addClassCleanup(stubs.stop)
        spec = importlib.util.spec_from_file_location(
            "is_generate_tests", ROOT / "__init__.py"
        )
        cls.rv = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.rv
        spec.loader.exec_module(cls.rv)
        cls.g = cls.rv.nodes.generate

    def setUp(self):
        self.sample = Mock(
            side_effect=lambda *args, **kwargs: (
                {"samples": torch.ones_like(args[8]["samples"])},
            )
        )
        self.condition = Mock(
            side_effect=lambda p, q, x, v, m: (p, q, {"samples": x, "noise_mask": m})
        )
        stub = patch.dict(
            sys.modules,
            {
                "nodes": NS(
                    common_ksampler=self.sample,
                    InpaintModelConditioning=lambda: NS(encode=self.condition),
                )
            },
        )
        stub.start()
        self.addCleanup(stub.stop)
        self.node = self.rv.NODE_CLASS_MAPPINGS["IDSwapSDXL"]()
        self.params = {
            k: v[1]["default"]
            for k, v in self.node.INPUT_TYPES()["required"].items()
            if "default" in v[1]
        }
        self.config = dict(
            context_dim=2048, transformer_depth=[0, 0, 2, 2, 10, 10], in_channels=4
        )
        self.params.update(
            model=NS(model=NS(model_config=NS(unet_config=self.config))),
            original_image=torch.zeros(2, 70, 87, 4),
            clip=NS(tokenize=str, encode_from_tokens_scheduled=str),
            vae=NS(encode=lambda x: x, decode=lambda x: x),
            resolution="Original",
            mask=torch.zeros(70, 87),
            face_model={"embedding": torch.ones(512)},
        )
        self.params["mask"][10:20] = 0.5

    def test_model_only(self):
        for ch in (4, 9):
            self.config["in_channels"] = ch
            self.sample.reset_mock()
            with (
                patch.object(self.g.faceid, "apply") as apply,
                patch.object(self.g.inpaint_mask, "reference_hair") as hair,
            ):
                final, original, mask, preview = self.node.run(**self.params)
                hair.assert_not_called()
                apply.assert_called_once()
                self.assertTrue(torch.allclose(final[:, :, :, 0], mask))
                self.assertTrue(torch.equal(final[mask == 0], original[mask == 0]))
                self.assertTrue(torch.equal(final[..., 3], original[..., 3]))
                self.assertTrue(torch.equal(preview[..., 2], mask))
                self.assertEqual(
                    [c.args[1] for c in self.sample.call_args_list], [0, 1]
                )
        self.assertEqual(self.condition.call_count, 2)

    def test_photo_priority(self):
        self.params.update(
            reference_image=torch.zeros(1, 70, 87, 3), face_model=object()
        )
        with (
            patch.object(self.g, "Masks"),
            patch.object(self.g.faceid, "apply") as apply,
            patch.object(
                self.g.inpaint_mask, "reference_hair", return_value=(None, "black hair")
            ) as hair,
            patch.object(
                self.g.inpaint_mask,
                "detect",
                return_value=NS(embedding=torch.ones(512)),
            ) as detect,
        ):
            self.node.run(**self.params)
            apply.assert_called_once()
            hair.assert_called_once()
            self.assertIn("black hair", self.sample.call_args.args[6])
            detect.return_value = None
            with self.assertRaisesRegex(ValueError, "reference_image"):
                self.node.run(**self.params)

    def test_empty_mask_and_invalid_inputs(self):
        self.params["mask"].zero_()
        self.assertIs(self.node.run(**self.params)[0], self.params["original_image"])
        self.sample.assert_not_called()
        for bad in (
            torch.zeros(512),
            torch.ones(511),
            torch.full((512,), float("nan")),
        ):
            with self.assertRaises(ValueError):
                self.g.faceid.identity({"embedding": bad})

    def test_guidance(self):
        f = self.g.faceid
        self.assertEqual(len(set(f.blocks())), 70)
        self.assertEqual(len(set(f.lora_map().values())), 560)
        q = torch.zeros(4, 3, 8)
        v = torch.ones(2, 4, 8)
        v[1] = 0
        attention = f.Attention((v, v), 0.5, (1, 5))

        def optimized(q, k, v, heads, **kw):
            return v.mean(1, keepdim=True).expand_as(q)

        with patch.dict(
            sys.modules,
            {"comfy.ldm.modules.attention": NS(optimized_attention=optimized)},
        ):
            extra = dict(n_heads=1, sigmas=[2], cond_or_uncond=[1, 0])
            out = attention(q, q, q, extra)
            self.assertTrue((out[:2] == 0).all() and (out[2:] == 0.5).all())
            extra["sigmas"] = [6]
            self.assertTrue(torch.equal(attention(q, q, q, extra), q))

    def test_gallery_jobs_preserve_individual_sizes(self):
        from PIL import Image

        engine = importlib.import_module(self.rv.__name__ + ".nodes.engine")

        class Processor:
            def reset(self):
                pass

            def close(self):
                pass

            def __call__(self, frame):
                return frame, False, None

        with (
            patch.object(engine, "prepare", return_value=Processor()),
            patch.object(self.g.faceid, "apply"),
        ):
            for i, (w, h) in enumerate([(73, 90), (101, 83), (80, 80)]):
                name = f"target {i}.png"
                Image.new("RGB", (w, h), (80 + i, 45, 10)).save(
                    Path(self.tmp.name) / name
                )
                (image,) = self.rv.PhotoLoad().load("input", name)
                self.params["original_image"] = image
                generated = self.node.run(**self.params)[0]
                _, final, _ = self.rv.PhotoSwap().swap(generated, face_model=object())
                self.assertEqual(final.shape, (1, h, w, 3))
                self.assertTrue(torch.equal(final[:, 0], image[:, 0]))
        self.assertEqual(self.sample.call_count, 3)

    def test_pose_checks(self):
        p = torch.tensor([[20.0, 20], [60, 20], [40, 40], [25, 60], [55, 60]]).numpy()
        face = NS(kps=p)
        moved = self.g.pose.mismatch
        self.assertIsNone(moved(face, NS(kps=p + 1)))
        self.assertTrue(moved(face, None))
        self.assertTrue(moved(face, NS(kps=p + 14)))
        self.assertTrue(moved(face, NS(kps=p * 1.45)))
        turn = p * 0
        turn[2, 0] = 5
        self.assertEqual(
            moved(NS(kps=p - turn), NS(kps=p + turn)), "head direction changed"
        )

    def test_pose_retry_and_fallback(self):
        g = self.g
        face = NS(kps=[[20, 20], [60, 20], [40, 40], [25, 60], [55, 60]])
        self.params.update(mask=None, denoise=0.85, faceid_strength=0)
        alpha = torch.ones(70, 87)
        alpha[:3] = 0
        for channels in [4, 9]:
            self.config["in_channels"] = channels
            self.sample.reset_mock()
            with (
                patch.object(g, "Masks"),
                patch.object(g.inpaint_mask, "automatic", return_value=alpha.numpy()),
                patch.object(
                    g.inpaint_mask,
                    "detect",
                    side_effect=[face, face, None, face, None, None],
                ),
            ):
                result, original, masks, preview = self.node.run(**self.params)
            self.assertEqual(
                [c.kwargs["denoise"] for c in self.sample.call_args_list],
                [0.55, 0.36, 0.55, 0.36],
            )
            self.assertEqual(
                [c.args[1] for c in self.sample.call_args_list], [0, 0, 1, 1]
            )
            noise = self.sample.call_args.args[8]["noise_mask"][0]
            self.assertLess(noise[40, 40].item(), 0.5)
            self.assertGreater(noise[8, 2].item(), 0.9)
            self.assertTrue(torch.equal(result[1], original[1]))
            self.assertGreater(result[0, 40, 40, 0].item(), 0.9)
            self.assertTrue(torch.equal(result[:, :3], original[:, :3]))
            self.assertTrue(torch.equal(masks[0], alpha))

    def test_pose_bypass(self):
        self.params.update(mask=None, denoise=0.85, faceid_strength=0)
        for region, enabled in [("Full Head", False), ("Hair Only", True)]:
            self.sample.reset_mock()
            with (
                patch.object(self.g, "Masks"),
                patch.object(
                    self.g.inpaint_mask,
                    "automatic",
                    return_value=torch.ones(70, 87).numpy(),
                ),
                patch.object(
                    self.g.inpaint_mask, "detect", return_value=object()
                ) as detect,
            ):
                self.node.run(
                    **{**self.params, "region": region, "pose_guard": enabled}
                )
            self.assertEqual(detect.call_count, 2)
            self.assertEqual(self.sample.call_args.kwargs["denoise"], 0.85)

    def test_graph(self):
        graph = json.loads((ROOT / "examples/IdentitySwap-SDXL.json").read_text())
        nodes = {n["id"]: n for n in graph["nodes"]}
        self.assertEqual(nodes[1]["type"], "IDSwapPhotoLoad")
        self.assertEqual(nodes[4]["type"], "IDSwapSDXL")
        self.assertEqual(nodes[5]["type"], "IDSwapPhotoSwap")
        for source, slot, target in [(1, 0, 4), (4, 0, 5), (5, 1, 6)]:
            self.assertTrue(
                any(
                    link[1:] == [source, slot, target, 0, "IMAGE"]
                    for link in graph["links"]
                )
            )
        for i, a, b, c, d, t in graph["links"]:
            self.assertIn(i, nodes[a]["outputs"][b]["links"])
            self.assertEqual(nodes[c]["inputs"][d]["link"], i)
            self.assertEqual(nodes[c]["inputs"][d]["type"], t)
            self.assertEqual(nodes[a]["outputs"][b]["type"], t)


if __name__ == "__main__":
    unittest.main()
