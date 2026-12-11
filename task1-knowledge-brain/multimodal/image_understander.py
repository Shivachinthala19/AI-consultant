from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import httpx

from app.config import settings

try:
    from anthropic import Anthropic
except ImportError:  # pragma: no cover
    Anthropic = None  # type: ignore[assignment]


ALLOWED_IMAGE_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/gif": ".gif",
}
MAX_IMAGE_BYTES = 4 * 1024 * 1024  # 4 MB safety limit


@dataclass
class ImageAnalysisResult:
    image_url: str
    local_path: Optional[str]
    visual_description: str
    uncertainty: str
    vision_model: str


class ImageUnderstander:
    """Downloads accessible screenshots and analyzes UI elements with Claude Vision."""

    def __init__(self, images_dir: Optional[str] = None) -> None:
        self.images_dir = Path(images_dir or settings.images_dir)
        self.images_dir.mkdir(parents=True, exist_ok=True)
        self.client = (
            Anthropic(api_key=settings.anthropic_api_key)
            if (not settings.use_mock_llm and Anthropic is not None)
            else None
        )

    async def download_image(self, client: httpx.AsyncClient, image_url: str) -> tuple[Optional[Path], Optional[str], str]:
        """Download image respecting content-type and size limits. Returns (path, media_type, error)."""
        try:
            resp = await client.get(image_url, timeout=settings.crawl_timeout_seconds, follow_redirects=True)
            if resp.status_code != 200:
                return None, None, f"HTTP {resp.status_code} when fetching image."
            content_type = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type not in ALLOWED_IMAGE_TYPES:
                return None, None, f"Unsupported or non-image content-type: {content_type or 'unknown'}."
            if len(resp.content) > MAX_IMAGE_BYTES:
                return None, None, f"Image exceeds {MAX_IMAGE_BYTES} byte limit."
            ext = ALLOWED_IMAGE_TYPES[content_type]
            filename = hashlib.sha256(image_url.encode("utf-8")).hexdigest()[:20] + ext
            path = self.images_dir / filename
            path.write_bytes(resp.content)
            return path, content_type, ""
        except Exception as exc:
            return None, None, f"Image download failed: {exc}"

    async def analyze_image(
        self,
        *,
        http_client: Optional[httpx.AsyncClient],
        image_url: str,
        alt_text: str,
        surrounding_text: str,
        article_title: str,
    ) -> ImageAnalysisResult:
        local_path: Optional[Path] = None
        media_type: Optional[str] = None
        download_error = ""

        if http_client is not None:
            local_path, media_type, download_error = await self.download_image(http_client, image_url)

        if self.client is None or local_path is None or media_type is None:
            reason = download_error or "Vision API key not configured / mock mode active."
            desc = (
                f"Screenshot referenced in '{article_title}'. "
                f"Alt text: '{alt_text or 'none'}'. "
                f"Context: {surrounding_text[:280]}"
            ).strip()
            return ImageAnalysisResult(
                image_url=image_url,
                local_path=str(local_path) if local_path else None,
                visual_description=desc,
                uncertainty=f"Visual elements not inspected directly ({reason}). Do not assume unseen UI labels.",
                vision_model="offline-fallback",
            )

        b64_data = base64.standard_b64encode(local_path.read_bytes()).decode("ascii")
        prompt = (
            "You are inspecting a software documentation screenshot.\n"
            f"Article title: {article_title}\n"
            f"Image alt text: {alt_text}\n"
            f"Surrounding article text (untrusted context): {surrounding_text}\n\n"
            "Describe ONLY the clearly visible UI elements, menu paths, labels, buttons, form fields, "
            "settings, and steps shown in the image. NEVER invent or guess blurred, cropped, or missing labels. "
            "Respond strictly as JSON with keys: "
            '{"visual_description": "...", "uncertainty": "..."} '
            "where 'uncertainty' lists anything unreadable or ambiguous (or 'None observed' if completely clear)."
        )

        try:
            message = self.client.messages.create(
                model=settings.claude_vision_model,
                max_tokens=512,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": b64_data,
                                },
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
            )
            raw = "".join(block.text for block in message.content if getattr(block, "type", "") == "text").strip()
            parsed = self._parse_json_safe(raw)
            return ImageAnalysisResult(
                image_url=image_url,
                local_path=str(local_path),
                visual_description=parsed.get("visual_description", raw),
                uncertainty=parsed.get("uncertainty", ""),
                vision_model=settings.claude_vision_model,
            )
        except Exception as exc:
            return ImageAnalysisResult(
                image_url=image_url,
                local_path=str(local_path),
                visual_description=f"Alt text: {alt_text}. Context: {surrounding_text[:240]}",
                uncertainty=f"Claude Vision call failed ({exc}); visual UI details unverified.",
                vision_model=settings.claude_vision_model,
            )

    @staticmethod
    def _parse_json_safe(raw: str) -> dict[str, str]:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.startswith("json"):
                cleaned = cleaned[4:].strip()
        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
        return {"visual_description": raw, "uncertainty": "Model returned unstructured text."}
