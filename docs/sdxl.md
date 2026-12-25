# Identity Swap (SDXL)

[Download the workflow](../examples/IdentitySwap-SDXL.json) and drop it onto the ComfyUI canvas. Select an original, a reference portrait and an installed checkpoint. The graph previews the edit mask and generated image, then saves the result of the final ReActor pass. To save only the SDXL result, connect its `final_image` directly to Save Image.

## Final expression after SDXL or Flux

[Download the separate LivePortrait workflow](../examples/IdentitySwap-Final-Expression.json). The standard SDXL example stays available for runs without a final expression pass.

1. Branch the original target photo **before generation** into **Final Expression (LivePortrait) → original_image**. In the SDXL example this is the gallery output. For a Flux workflow, branch the original image before Flux edits it.
2. Run the generated image through Image FaceSwap. Set **Expression Transfer** to **Off** there. Recheck this setting after changing FaceSwap presets.
3. Connect FaceSwap **final_image** to **swapped_image** and optionally **swap_mask** to **swap_mask**. Send the new node's **final_image** to Save Image.
4. Start with strength 0.85. Reduce it if facial details soften. Zero bypasses the node.

The original drives facial expression. The reference portrait or FACE_MODEL supplies identity to the earlier swap. LivePortrait uses the pose of the completed swap and cannot repair a head turned the wrong way. It aligns the two faces independently, renders at 512 × 512 and blends the change back at the swapped image's resolution. BiSeNet and XSeg restrict the effect to visible facial regions.

A supplied mask selects the face with the most overlap and protects pixels outside the mask. Without it the largest swapped face is used. For group shots the driver is matched by relative image position, so keep the framing similar. Empty masks and missing faces leave the affected result unchanged. Batches accept one original per result or a single shared driver. LivePortrait [weights](models.md) download on first use.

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

## Keep the target pose

**Pose Guard** defaults to on for automatic Full Head and Face Only masks. The original target supplies position and orientation. The reference supplies identity. The sampler preserves more of the original around the eyes, nose and mouth while leaving more freedom around the head. The preview shows the final compositing mask, so you can still see the entire region being edited.

ComfyUI computes the starting schedule using `int(steps / denoise)`. With four steps, 0.85 uses the full four-step schedule, which can erase the original facial layout. Pose Guard caps denoise at 0.55 even on older workflows. Lower settings still apply. For a stronger change to hair, try a separate Hair Only pass.

The node detects the largest face again after compositing. It checks landmark position, scale, turn, pitch, yaw and roll against the target. If detection fails or the pose changes too far, it retries once at 0.36 with the same seed when the first strength was higher. A failed retry or a failed low-strength attempt passes the unmodified target to the next node. The console reports the reason. ReActor can still swap that original, but the SDXL preview will show no edit for that photo.

These checks are approximate and add a detector pass plus an extra sampling pass on retries. Hair Only and external masks bypass the guard. Switch Pose Guard off to allow unrestricted denoise and skip validation.

## Starting settings

| Checkpoint | Steps | CFG | Sampler | Scheduler |
| --- | ---: | ---: | --- | --- |
| Four-step SDXL Lightning | 4 | 1 | euler | sgm_uniform |
| Standard SDXL | 25 | 5 | dpmpp_2m | karras |

Start with denoise 0.55, FaceID 0.85 and FaceID LoRA 0.6. Lower denoise to preserve more of the source. At CFG 1 the negative prompt usually has no effect. FaceID start and end apply to attention on the full schedule. The LoRA stays active throughout sampling. FaceID strength zero disables both identity components.

The node processes the whole frame at the chosen longest edge, rounded to multiples of eight. Use 768 for a first pass or 1024 for more detail. The result is composited at original resolution. Black mask pixels stay unchanged. White selects the generated image and gray blends it with the source.

Automatic masks use the largest target face. Padding and feather are in source pixels. Occlusion protection uses XSeg over the inner face. A supplied MASK bypasses automatic target selection, padding, feather and occlusion protection. Supply one mask or one per target. A batch shares one identity and runs sequentially with seed + image index. Enable diagnostics for timing.

The offline tests exercise conditioning, reference priority, batch handling, masks and graph wiring with a simulated sampler. Image quality and speed depend on the checkpoint and hardware.
