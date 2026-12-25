# ComfyUI Identity Swap

Nine image nodes for ComfyUI. Select portraits, build a reusable ReActor face model, swap a face and apply camera effects. The image tools are adapted from [RV Studio](https://github.com/Duconja/RVStudio/tree/c6d7609d7854f6cfa06705b4ff676201f1510a34). You can install both packs together.

**[Download the starter workflow](examples/IdentitySwap-Starter.json)** · [Model setup](docs/models.md) · [Identity Builder](docs/identity-builder.md)

[SDXL workflow](examples/IdentitySwap-SDXL.json) · [SDXL with final LivePortrait pass](examples/IdentitySwap-Final-Expression.json) · [FaceID setup and settings](docs/sdxl.md)

Use SDXL to redraw a masked region before the final ReActor pass. All previous workflows still run without diffusion.

## Installation

Use the Python environment that runs ComfyUI. From the ComfyUI directory, run the following commands.

```sh
git clone https://github.com/Duconja/ComfyUI-IdentitySwap.git custom_nodes/ComfyUI-IdentitySwap
python -m pip install -r custom_nodes/ComfyUI-IdentitySwap/requirements.txt
```

For FaceSwap and Identity Builder install [ComfyUI-ReActor](https://github.com/Gourieff/ComfyUI-ReActor) with the reactor_core modules. Missing [model files](docs/models.md) download on first use. Check model licenses before running. For SDXL, supply your own full checkpoint with CLIP and VAE. Gallery and camera nodes work independently of ReActor.

Restart ComfyUI and refresh the browser. Look under **Identity Swap** for nodes prefixed **IS •**. Existing RV Studio workflows still use their original nodes. Optional models share the existing ComfyUI model folders. This extension uses its own gallery endpoints and analysis cache.

## First swap

1. Drop [IdentitySwap-Starter.json](examples/IdentitySwap-Starter.json) onto the canvas.
2. Select a target in **Load Image Gallery** and choose the reference portrait in **Load Image**.
3. Run **Queue**. The workflow previews the original and mask, then writes a PNG under output/IdentitySwap. Refresh **Image Gallery** to see the result.
4. Enable hair or head adjustments and select a camera profile if desired. Both effects start off. For a batch, Ctrl-click individual targets or Shift-click a range and use **Queue selected**.

## Loader folders and favorites

Choose a folder separately on each loader and save the workflow. Each loader restores its own server folder, even when no file is selected. Use **☆** to add a shortcut and **★** to remove it. The favorites menu is shared between loaders of the same type in this pack. Choosing a shortcut changes only the current loader.

In Chrome or Edge on **localhost or HTTPS**, click **Local folder**, choose a directory and click **☆**. Save the workflow to reopen that folder on the same loader. You can also choose it from **★ Folders** in another loader of the same type. The gallery reads the directory again when opened. Use **↻** to refresh it. If the browser asks for read access, select the favorite or click **↻** and allow access. No files are uploaded merely by bookmarking a folder.

Local favorites store read-only directory handles in the browser profile for this ComfyUI address and port. Clearing site data removes them. Without persistent directory access, favorites labeled **(tab)** last only in the current tab. Existing tab-only favorites need to be picked and starred again with the new picker. Server favorites continue to work independently.

Local gallery files selected for processing are copied to input/IdentitySwapImports. To expose additional server folders set RV_VIDEO_ROOTS to a list separated by semicolons on Windows or colons on Linux. Only expose folders you intend ComfyUI clients to read.

## Nodes

| Node | Purpose |
| --- | --- |
| Load Image Gallery | Browse server folders or pick a local folder. Search, sort, preview and queue images. |
| Image Gallery | Browse images without executing the graph. |
| [Identity Builder](examples/IdentitySwap-Identity-Builder.json) | Compare candidate identities from portraits. Save ReActor safetensors with optional head geometry. Also accepts an RV Studio video connection. |
| [Identity Swap (SDXL)](docs/sdxl.md) | Inpaint the head, face, hair or a supplied mask using a portrait or a saved FACE_MODEL. |
| [ReActor Image FaceSwap](examples/IdentitySwap-Image-Face-Swap.json) | Select a target face, adjust detection, occlusion, restoration, expression transfer and color matching. Outputs original, final and mask. |
| [Final Expression (LivePortrait)](examples/IdentitySwap-Final-Expression.json) | Apply the expression from the original target after the final swap. [Wiring and settings](docs/sdxl.md#final-expression-after-sdxl-or-flux). |
| [Image FaceSwap Add-ons](examples/IdentitySwap-Hair-Transfer.json) | Independently enable Hair Color, Hair Volume and Head Morph. |
| [Studio FX](examples/IdentitySwap-Camera-Realism.json) | Apply a camera profile with adjustable strength. |
| [Phone Camera FX](examples/IdentitySwap-Phone-Camera-FX.json) | Simulate smartphone capture and compression. |

In ReActor Image FaceSwap, a connected FACE_MODEL supplies identity. A connected reference image takes priority for head shape and supplies hair measurements. Without a photo, Head Morph reads compatible embedded geometry. Classic models without geometry still work with ordinary face swapping.

## Responsible use

Use images and likenesses with permission and label edited results. Do not impersonate people, falsify evidence or present an edited image as an authentic photograph. Check all model licenses. No model weights are bundled. The [LivePortrait license](nodes/lp/LICENSE) is included with its implementation. Head Morph uses Face Mesh and does not require MICA or FLAME.
