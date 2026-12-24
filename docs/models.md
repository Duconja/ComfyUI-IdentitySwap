# Model setup

[Identity Swap](../README.md)

For [SDXL generation](sdxl.md), provide a complete checkpoint with CLIP and VAE. Install the ReActor extension separately for detection and final swaps.

## Additional models

Identity Swap downloads missing optional weights from GitHub, Hugging Face and Google Cloud Storage when the selected mode first needs them. The console shows file progress. SHA-256 is checked before each download is moved into place. Existing ReActor and restoration weights are reused. Your source images and portraits are not sent to those services. Downloads may take time before frame progress begins. Set `RV_OFFLINE=1` before starting ComfyUI to disable this pack's downloads. Other extensions manage their own settings. Review [InsightFace licensing](https://github.com/deepinsight/insightface#license) and the [FaceID terms](https://huggingface.co/h94/IP-Adapter-FaceID) before running. Automatic downloads do not grant usage rights.

| Model | Location and approximate download |
| --- | --- |
| FaceID SDXL | `models/ipadapter/ip-adapter-faceid_sdxl.bin` when identity conditioning is enabled, about 1 GB. |
| buffalo_l | Five files under `models/insightface/models/buffalo_l`. Only missing files download before ReActor face analysis. |
| INSwapper 128 | `models/insightface/inswapper_128.onnx` for final swaps and builder swap tests, about 555 MB. An explicit RV_INSWAPPER path must exist. |
| Restoration | Selected GFPGAN, GPEN 512/1024 or CodeFormer ONNX in `models/facerestore_models`. Adaptive prefers compatible local files, then downloads GFPGAN 1.4. If unavailable it falls back to local sharpening. Off skips the download. |
| BiSeNet | Searches `models/face_parsing` for `bisenet_resnet_18.onnx`, `bisenet_resnet18.onnx` or `resnet18.onnx`. Downloads the reference model if missing, 53 MB. |
| XSeg | `models/face_parsing/xseg_1.onnx`, 71 MB for Hybrid. |
| MediaPipe mesh | `models/rvstudio/mesh.onnx`, 5 MB for Balanced. No separate MediaPipe Python installation is required. |
| Hair Segmenter and MODNet | Optional hair refinement under `models/face_parsing`. |
| LivePortrait | About 522 MB in `models/liveportrait/base_models` and `models/liveportrait/retargeting_models`. Use the original PyTorch weights listed in [weights.json](../nodes/weights.json). |

Set `REACTOR_PATH`, `RV_INSWAPPER` or `RV_PARSER` to override the ReActor folder, swap model or parser path. The standard 19-class parser uses skin 1, eyebrows 2–3, eyes 4–5, glasses 6, nose 10, mouth interior 11 and lips 12–13. Use `RV_LABELS=legacy` only if your model documents nose 2 and glasses 3. The known reference model always uses the standard layout. The console reports the active mask provider.

To download all additional models in advance from a standard ComfyUI installation, run the following command from the ComfyUI root. For custom model paths, use the node's automatic downloads instead.

```cmd
venv\Scripts\python.exe custom_nodes\ComfyUI-IdentitySwap\nodes\assets.py --liveportrait
```
