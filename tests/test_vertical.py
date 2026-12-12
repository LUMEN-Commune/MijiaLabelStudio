from dataclasses import replace

import pytest
from PIL import Image, ImageChops

from label_renderer import LabelSpec, TextBlock, render_display_preview, render_label


def ink_box(image):
    return ImageChops.invert(image.convert("L")).getbbox()


def previews(spec, scale=4):
    result = render_label(spec)
    native = Image.frombytes("1", (96, result.length_dots), result.raster)
    assert ImageChops.invert(native).transpose(Image.Transpose.ROTATE_270).tobytes() == (
        result.image.tobytes()
    )
    return result, render_display_preview(spec, result, scale=scale)


@pytest.mark.parametrize(
    "text,family,align,scale",
    [
        ("abcgj", "Arial", "left", 1),
        ("-----", "Arial", "center", 8),
        ("\n顶部\n\n底部\n", "宋体", "right", 4),
        ("文字gj\n逗号，", "微软雅黑", "center", 3),
    ],
)
def test_top_and_bottom_move_the_whole_ink_layout(text, family, align, scale):
    block = TextBlock(
        text=text, x_dots=13, y_dots=7, width_dots=155, height_dots=78,
        font_family=family, font_px=21, align=align,
    )
    center, center_display = previews(LabelSpec(text_blocks=[block]), scale)
    for valign in ("top", "bottom"):
        result, display = previews(LabelSpec(text_blocks=[replace(block, valign=valign)]), scale)
        assert result.block_font_sizes == center.block_font_sizes
        assert result.warnings == center.warnings
        for before, after, factor in (
            (center.image, result.image, 1), (center_display, display, scale),
        ):
            before_box, after_box = ink_box(before), ink_box(after)
            assert after_box[::2] == before_box[::2]
            assert after.crop(after_box).tobytes() == before.crop(before_box).tobytes()
            if valign == "top":
                assert after_box[1] == block.y_dots * factor
            else:
                assert after_box[3] == (block.y_dots + block.height_dots) * factor


def test_default_center_matches_legacy_single_text_layout():
    legacy = LabelSpec(text="Hello\n世界", align="right")
    margin = legacy.margin_dots
    old_block = TextBlock(
        legacy.text, margin, margin, legacy.length_mm * 8 - 2 * margin, 96 - 2 * margin,
        legacy.font_family, legacy.font_px, legacy.bold, legacy.align, legacy.autofit,
    )
    assert old_block.valign == "center"
    existing, existing_display = previews(legacy)
    result, display = previews(LabelSpec(text_blocks=[old_block]))
    explicit, explicit_display = previews(LabelSpec(text_blocks=[replace(old_block, valign="center")]))
    assert result.raster == explicit.raster == existing.raster
    assert display.tobytes() == explicit_display.tobytes() == existing_display.tobytes()


@pytest.mark.parametrize("valign", ["", "Top", "left", None, 1, []])
def test_invalid_vertical_alignment(valign):
    spec = LabelSpec(text_blocks=[TextBlock(valign=valign)])
    with pytest.raises(ValueError, match="valign"):
        render_label(spec)
    with pytest.raises(ValueError, match="valign"):
        render_display_preview(spec)


@pytest.mark.parametrize("valign", ["top", "bottom"])
def test_overlaps_preserve_ink_inside_the_other_blocks_transparent_glyphs(valign):
    overlay = TextBlock(text="OO", font_family="Arial", font_px=45, valign=valign,
                        x_dots=0, y_dots=0, width_dots=80, height_dots=96)
    underlay = replace(overlay, text="III", x_dots=13)
    base, base_display = previews(LabelSpec(text_blocks=[underlay]))
    front, front_display = previews(LabelSpec(text_blocks=[overlay]))
    combined, combined_display = previews(LabelSpec(text_blocks=[underlay, overlay]))
    assert combined.image.tobytes() == ImageChops.darker(base.image, front.image).tobytes()
    crop = ink_box(front_display)
    front_pixels = front_display.crop(crop).tobytes()
    base_pixels = base_display.crop(crop).tobytes()
    combined_pixels = combined_display.crop(crop).tobytes()
    assert any(before < 255 and upper == 255 for before, upper in zip(base_pixels, front_pixels))
    for before, upper, merged in zip(base_pixels, front_pixels, combined_pixels):
        if upper == 255:
            assert merged == before
        assert merged <= min(before, upper)
