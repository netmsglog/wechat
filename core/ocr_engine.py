"""OCR engine wrapping the compiled Swift Vision helper."""

import subprocess
import json
import os
import logging
from dataclasses import dataclass
from typing import List, Optional

from config import OCR_BINARY, OCR_LANGUAGES, OCR_MIN_CONFIDENCE, PROJECT_ROOT
from utils.retry import retry

logger = logging.getLogger(__name__)


@dataclass
class OCRBlock:
    """A block of text recognized by OCR."""
    text: str
    x: float
    y: float
    width: float
    height: float
    confidence: float

    @property
    def center_x(self) -> float:
        return self.x + self.width / 2

    @property
    def center_y(self) -> float:
        return self.y + self.height / 2

    @property
    def right(self) -> float:
        return self.x + self.width

    @property
    def bottom(self) -> float:
        return self.y + self.height


def ensure_ocr_binary():
    """Compile OCR helper if binary doesn't exist."""
    if os.path.exists(OCR_BINARY):
        return

    swift_src = os.path.join(PROJECT_ROOT, "ocr_helper.swift")
    if not os.path.exists(swift_src):
        raise FileNotFoundError(f"OCR source not found: {swift_src}")

    logger.info("Compiling OCR helper...")
    result = subprocess.run(
        ["swiftc", "-O", "-o", OCR_BINARY, swift_src],
        capture_output=True, text=True, timeout=60
    )
    if result.returncode != 0:
        raise RuntimeError(f"Failed to compile OCR helper: {result.stderr}")
    logger.info("OCR helper compiled successfully")


@retry(max_retries=2)
def run_ocr(image_path: str, languages: Optional[List[str]] = None) -> List[OCRBlock]:
    """Run OCR on an image file.

    Args:
        image_path: Path to the image file.
        languages: List of language codes. Defaults to config.

    Returns:
        List of OCRBlock sorted by Y position (top to bottom).
    """
    ensure_ocr_binary()

    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    langs = languages or OCR_LANGUAGES
    lang_str = ",".join(langs)

    result = subprocess.run(
        [OCR_BINARY, image_path, lang_str],
        capture_output=True, text=True, timeout=30
    )

    if result.returncode != 0:
        raise RuntimeError(f"OCR failed: {result.stderr.strip()}")

    try:
        raw_results = json.loads(result.stdout)
    except json.JSONDecodeError as e:
        logger.error("OCR output parse error: %s\nOutput: %s", e, result.stdout[:200])
        return []

    blocks = []
    for item in raw_results:
        confidence = item.get("confidence", 0)
        if confidence < OCR_MIN_CONFIDENCE:
            continue

        block = OCRBlock(
            text=item["text"],
            x=item["x"],
            y=item["y"],
            width=item["width"],
            height=item["height"],
            confidence=confidence
        )
        blocks.append(block)

    # Already sorted by Y in Swift, but ensure it
    blocks.sort(key=lambda b: b.y)
    return blocks


def group_blocks_by_line(blocks: List[OCRBlock],
                         y_tolerance: float = 10.0) -> List[List[OCRBlock]]:
    """Group OCR blocks into lines based on Y proximity.

    Blocks with similar Y positions (within tolerance) are considered
    part of the same line. Within each line, blocks are sorted by X.
    """
    if not blocks:
        return []

    lines: List[List[OCRBlock]] = []
    current_line: List[OCRBlock] = [blocks[0]]
    current_y = blocks[0].center_y

    for block in blocks[1:]:
        if abs(block.center_y - current_y) <= y_tolerance:
            current_line.append(block)
        else:
            current_line.sort(key=lambda b: b.x)
            lines.append(current_line)
            current_line = [block]
            current_y = block.center_y

    if current_line:
        current_line.sort(key=lambda b: b.x)
        lines.append(current_line)

    return lines
