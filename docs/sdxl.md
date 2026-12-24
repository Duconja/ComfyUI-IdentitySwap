# Identity Swap (SDXL)

[Download the workflow](../examples/IdentitySwap-SDXL.json) and drop it onto the ComfyUI canvas. Select an original, a reference portrait and an installed checkpoint. The graph previews the edit mask and generated image, then saves the result of the final ReActor pass. To save only the SDXL result, connect its `final_image` directly to Save Image.

## Queue multiple targets

Connect **Load Image Gallery** to SDXL **original_image** as shown in the example. Ctrl-click or Cmd-click thumbnails to toggle them, Shift-click a range, or use **Select visible**. Press **Queue selected** in the gallery. The regular ComfyUI Queue button processes the active photo only.

Each target becomes a separate prompt, preserving its own dimensions and the current SDXL seed. Choose one reference or saved identity for the run. Local folder selections are copied to `input/IdentitySwapImports`. The gallery can skip matching jobs with confirmed saved outputs. Use **Reset completed list** in Image FaceSwap to reset saved progress. The gallery also supports SDXL directly into Save Image or Preview Image without ReActor.

## Install once

1. Install a standard full-depth SDXL base or SDXL inpainting checkpoint in `ComfyUI/models/checkpoints`. The example defaults target a four-step Lightning checkpoint with text encoders and a VAE. Select your local filename before queuing. The example uses the checkpoint's CLIP and VAE outputs. If your checkpoint omits either component, connect compatible loaders yourself.
2. The first run with FaceID enabled automatically downloads [ip-adapter-faceid_sdxl.bin](https://huggingface.co/h94/IP-Adapter-FaceID/resolve/main/ip-adapter-faceid_sdxl.bin) to `ComfyUI/models/ipadapter/ip-adapter-faceid_sdxl.bin`. Use the original standard FaceID SDXL file. Plus, Portrait, SD 1.5 and other variants have incompatible inputs. Check the [model card and research restrictions](https://huggingface.co/h94/IP-Adapter-FaceID) before use. The file is loaded locally on demand.
3. Follow the [ReActor setup](../README.md#installation) for face detection and the final swap. Automatic segmentation uses the existing [optional models](models.md).
4. Restart ComfyUI. The node applies the FaceID LoRA inside the adapter file. Loading a second copy would double its effect. Additional style or acceleration LoRAs can go between Load Checkpoint and the node. Avoid stacking another attention replacement. No external IPAdapter nodes or CLIP Vision encoder are needed.

## Choose one identity

- **Portrait** — Connect a portrait to both reference inputs. The SDXL node uses the largest detected face in the first reference image. A connected image always wins over a saved model. If detection fails, the node reports it so a different identity cannot silently take over.
- **Saved model** — Disconnect both reference wires and connect a ReActor Load Face Model or Identity Builder FACE_MODEL output to both nodes. SDXL uses the normalized 512-value InsightFace embedding. The separate ReActor final pass retains its existing model-first priority, so use the same single source for both steps.
- **Hair** — Full Head and Hair Only can estimate a color hint and allow extra mask width from a portrait. Face Only skips this. Without a portrait, reference hair analysis is skipped. The target hair is still segmented in head and hair modes. Describe hairstyle and color in the prompt as needed. For long hair extending beyond the existing silhouette, supply an expanded custom mask. FaceID alone does not encode a hairstyle.

## Starting settings

| Checkpoint | Steps | CFG | Sampler | Scheduler |
| --- | ---: | ---: | --- | --- |
| Four-step SDXL Lightning | 4 | 1 | euler | sgm_uniform |
| Standard SDXL | 25 | 5 | dpmpp_2m | karras |

Start with denoise 0.85, FaceID 0.85 and FaceID LoRA 0.6. Lower denoise to preserve more of the source. At CFG 1 the negative prompt usually has no effect. FaceID start and end apply to attention on the full schedule. The LoRA stays active throughout sampling. FaceID strength zero disables both identity components.

The node processes the whole frame at the chosen longest edge, rounded to multiples of eight. Use 768 for a first pass or 1024 for more detail. The result is composited at original resolution. Black mask pixels stay unchanged. White selects the generated image and gray blends it with the source.

Automatic masks use the largest target face. Padding and feather are in source pixels. Occlusion protection uses XSeg over the inner face. A supplied MASK bypasses automatic target selection, padding, feather and occlusion protection. Supply one mask or one per target. A batch shares one identity and runs sequentially with seed + image index. Enable diagnostics for timing.

The offline tests exercise conditioning, reference priority, batch handling, masks and graph wiring with a simulated sampler. Image quality and speed depend on the checkpoint and hardware.
