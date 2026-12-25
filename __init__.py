"""Image tools for ComfyUI Identity Swap."""

from .nodes.photos import PhotoLoad, PhotoSwap
from .nodes.hair import PhotoAddons
from .nodes.generate import IdentitySwap
from .nodes.final_expression import FinalExpression
from .nodes.identity import IdentityBuilder
from .nodes.camera import CameraRealism
from .nodes.phone import PhoneCameraFX

WEB_DIRECTORY = "./web"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]


class ImageViewer:
    CATEGORY = "Identity Swap"
    RETURN_TYPES = ()
    FUNCTION = "view"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"folder": ("STRING", {"default": "output"})}}

    def view(self, folder):
        return ()


NODE_CLASS_MAPPINGS = {
    "IDSwapFinalExpression": FinalExpression,
    "IDSwapSDXL": IdentitySwap,
    "IDSwapPhotoLoad": PhotoLoad,
    "IDSwapImageViewer": ImageViewer,
    "IDSwapIdentityBuilder": IdentityBuilder,
    "IDSwapPhotoSwap": PhotoSwap,
    "IDSwapPhotoAddons": PhotoAddons,
    "IDSwapCameraRealism": CameraRealism,
    "IDSwapPhoneCameraFX": PhoneCameraFX,
}
NODE_DISPLAY_NAME_MAPPINGS = {
    "IDSwapFinalExpression": "IS • Final Expression (LivePortrait)",
    "IDSwapSDXL": "IS • Identity Swap (SDXL)",
    "IDSwapPhotoLoad": "IS • Load Image Gallery",
    "IDSwapImageViewer": "IS • Image Gallery",
    "IDSwapIdentityBuilder": "IS • Identity Builder",
    "IDSwapPhotoSwap": "IS • ReActor Image FaceSwap",
    "IDSwapPhotoAddons": "IS • Image FaceSwap Add-ons",
    "IDSwapCameraRealism": "IS • Studio FX",
    "IDSwapPhoneCameraFX": "IS • Phone Camera FX",
}
