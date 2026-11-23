"""OpenCV Shift-Map content-aware removal adapter implementing the ContentRemover port."""

import cv2
import numpy as np
from numpy.typing import NDArray

from finecut.domain.models import BaseImage, Rect

ROI_CONTEXT_PADDING_PX = 64
MAX_ROI_CONTEXT_PADDING_PX = 160
FALLBACK_INPAINT_RADIUS_PX = 5.0


class OpenCvContentRemover:
    """Fills a rectangular region using patch-based Shift-Map inpainting in CIE Lab space."""

    def __init__(
        self,
        context_padding_px: int = ROI_CONTEXT_PADDING_PX,
        fallback_radius_px: float = FALLBACK_INPAINT_RADIUS_PX,
    ) -> None:
        self._context_padding_px = context_padding_px
        self._fallback_radius_px = fallback_radius_px

    def remove_content(self, source: BaseImage, region: Rect) -> BaseImage:
        """Remove content inside `region` (logical coords) and return a new immutable BaseImage."""
        encoded_buf = np.frombuffer(source.png_bytes, dtype=np.uint8)
        decoded = cv2.imdecode(encoded_buf, cv2.IMREAD_UNCHANGED)
        if decoded is None or decoded.size == 0:
            raise ValueError("Failed to decode BaseImage png_bytes for content removal.")

        img_h, img_w = int(decoded.shape[0]), int(decoded.shape[1])
        dpr = source.device_pixel_ratio

        x0 = max(0, min(img_w - 1, round(region.x * dpr)))
        y0 = max(0, min(img_h - 1, round(region.y * dpr)))
        x1 = max(x0 + 1, min(img_w, round((region.x + region.width) * dpr)))
        y1 = max(y0 + 1, min(img_h, round((region.y + region.height) * dpr)))

        sel_w = x1 - x0
        sel_h = y1 - y0
        max_pad = round(MAX_ROI_CONTEXT_PADDING_PX * dpr)
        pad = min(max_pad, max(round(self._context_padding_px * dpr), sel_w // 2, sel_h // 2))

        roi_x0 = max(0, x0 - pad)
        roi_y0 = max(0, y0 - pad)
        roi_x1 = min(img_w, x1 + pad)
        roi_y1 = min(img_h, y1 + pad)

        roi_h = roi_y1 - roi_y0
        roi_w = roi_x1 - roi_x0
        hole_y0, hole_y1 = y0 - roi_y0, y1 - roi_y0
        hole_x0, hole_x1 = x0 - roi_x0, x1 - roi_x0

        if decoded.ndim == 2:
            roi_bgr: NDArray[np.uint8] = np.asarray(
                cv2.cvtColor(decoded[roi_y0:roi_y1, roi_x0:roi_x1], cv2.COLOR_GRAY2BGR),
                dtype=np.uint8,
            )
        else:
            roi_bgr = np.ascontiguousarray(
                decoded[roi_y0:roi_y1, roi_x0:roi_x1, :3],
                dtype=np.uint8,
            )

        inpainted_bgr = self._inpaint_roi_bgr(
            roi_bgr=roi_bgr,
            roi_h=roi_h,
            roi_w=roi_w,
            hole_bounds=(hole_y0, hole_y1, hole_x0, hole_x1),
            dpr=dpr,
        )

        result = decoded.copy()
        filled_patch = inpainted_bgr[hole_y0:hole_y1, hole_x0:hole_x1]
        if result.ndim == 3 and result.shape[2] == 4:
            result[y0:y1, x0:x1, :3] = filled_patch
            result[y0:y1, x0:x1, 3] = 255
        elif result.ndim == 3:
            result[y0:y1, x0:x1, :3] = filled_patch
        else:
            result[y0:y1, x0:x1] = cv2.cvtColor(filled_patch, cv2.COLOR_BGR2GRAY)

        ok, encoded = cv2.imencode(".png", result)
        if not ok:
            raise RuntimeError("Failed to encode inpainted image as PNG.")

        return BaseImage(
            width=img_w,
            height=img_h,
            png_bytes=encoded.tobytes(),
            device_pixel_ratio=source.device_pixel_ratio,
        )

    def _inpaint_roi_bgr(
        self,
        roi_bgr: NDArray[np.uint8],
        roi_h: int,
        roi_w: int,
        hole_bounds: tuple[int, int, int, int],
        dpr: float,
    ) -> NDArray[np.uint8]:
        hole_y0, hole_y1, hole_x0, hole_x1 = hole_bounds

        # cv2.xphoto.INPAINT_SHIFTMAP uses 255 = valid pixels, 0 = hole to fill.
        valid_mask = np.full((roi_h, roi_w), 255, dtype=np.uint8)
        valid_mask[hole_y0:hole_y1, hole_x0:hole_x1] = 0

        if int(np.count_nonzero(valid_mask)) >= 16:
            try:
                roi_lab = cv2.cvtColor(roi_bgr, cv2.COLOR_BGR2Lab)
                dst_lab = np.empty_like(roi_lab)
                cv2.xphoto.inpaint(roi_lab, valid_mask, dst_lab, cv2.xphoto.INPAINT_SHIFTMAP)
                return np.asarray(cv2.cvtColor(dst_lab, cv2.COLOR_Lab2BGR), dtype=np.uint8)
            except cv2.error:
                pass

        # Fallback when selection covers nearly the entire image with insufficient context.
        hole_mask = np.zeros((roi_h, roi_w), dtype=np.uint8)
        hole_mask[hole_y0:hole_y1, hole_x0:hole_x1] = 255
        radius = max(3.0, self._fallback_radius_px * dpr)
        return np.asarray(cv2.inpaint(roi_bgr, hole_mask, radius, cv2.INPAINT_NS), dtype=np.uint8)
