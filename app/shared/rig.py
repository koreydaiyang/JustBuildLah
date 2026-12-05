"""Turns a guide picture into a paper puppet, with Pillow only.

1. cut_out(): remove the plain background so the guide can stand inside a real photo.
2. build(): given body points found by the vision model, slice each arm and leg off at
   its joint and keep it as its own layer with a hinge point, so the browser can turn it.

The model's points are treated as hints, not truth: every limb is checked against the
actual pixels, and a limb that cannot be separated cleanly simply stays part of the body.
"""

from __future__ import annotations

import colorsys
import io
import math
from dataclasses import dataclass, field

from PIL import Image, ImageChops, ImageDraw, ImageFilter

SPRITE_EDGE = 640
NEAR_WHITE = 228
LIMBS = {
    "arm_l": ("left_shoulder", "left_hand"),
    "arm_r": ("right_shoulder", "right_hand"),
    "leg_l": ("left_hip", "left_foot"),
    "leg_r": ("right_hip", "right_foot"),
}
Point = tuple[float, float]

# A generated guide is painted on one flat colour instead of white, so the gaps an arm
# encloses (a hand on a hip, a wave beside the head) can be removed too, and white eyes
# or a white shirt are never mistaken for background. name -> (colour, hue in degrees)
BACKDROPS = {"magenta": ((255, 0, 255), 300), "green": ((0, 255, 0), 120), "blue": ((0, 0, 255), 240)}


def pick_backdrop(data: bytes) -> str:
    """The backdrop colour a drawing uses least, so it cannot be confused with the figure."""
    try:
        small = Image.open(io.BytesIO(data)).convert("RGB")
        small.thumbnail((96, 96))
    except Exception:
        return "magenta"
    used = dict.fromkeys(BACKDROPS, 0)
    for red, green, blue in small.get_flattened_data() if hasattr(small, "get_flattened_data") else small.getdata():
        hue, saturation, value = colorsys.rgb_to_hsv(red / 255, green / 255, blue / 255)
        if saturation < 0.25 or value < 0.2:
            continue
        for name, (_colour, key_hue) in BACKDROPS.items():
            distance = abs(hue * 360 - key_hue)
            if min(distance, 360 - distance) < 50:
                used[name] += 1
    return min(used, key=used.get)  # ties go to the first listed


def _keyed_alpha(rgba: Image.Image, backdrop: str) -> tuple[Image.Image, Image.Image] | None:
    """Transparency for a picture painted on a flat backdrop colour, plus the picture
    with the colour fringe taken off its edge. None when the corners are not that colour
    (the model ignored the request), so the caller can fall back to the white method."""
    key = BACKDROPS[backdrop][0]
    rgb = rgba.convert("RGB")
    width, height = rgb.size
    patch = max(4, min(width, height) // 64)
    corners = [
        rgb.crop(box).resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
        for box in (
            (0, 0, patch, patch),
            (width - patch, 0, width, patch),
            (0, height - patch, patch, height),
            (width - patch, height - patch, width, height),
        )
    ]
    if any(max(abs(corner[i] - key[i]) for i in range(3)) > 96 for corner in corners):
        return None
    painted = tuple(sum(corner[i] for corner in corners) // 4 for i in range(3))  # what the model really used
    red, green, blue = ImageChops.difference(rgb, Image.new("RGB", rgb.size, painted)).split()
    far = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    alpha = far.point(lambda v: 0 if v <= 70 else 255 if v >= 150 else round((v - 70) * 255 / 80))
    alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.6))
    # Edge pixels are a blend with the backdrop; paint them white so no coloured rim is left.
    rim = far.point(lambda v: 255 if v < 150 else 0)
    cleaned = rgb.copy()
    cleaned.paste((255, 255, 255), mask=rim)
    return alpha, cleaned.convert("RGBA")


@dataclass
class Cutout:
    sprite: Image.Image  # RGBA, cropped to the figure
    # maps a point given as a fraction of the source picture to sprite pixels
    origin: Point = (0.0, 0.0)
    scale: Point = (1.0, 1.0)

    def to_sprite(self, fx: float, fy: float) -> Point:
        return (fx - self.origin[0]) * self.scale[0], (fy - self.origin[1]) * self.scale[1]


@dataclass
class Layer:
    name: str
    image: Image.Image
    pivot: Point
    tip: Point


@dataclass
class Puppet:
    sprite: Image.Image
    body: Image.Image | None = None
    limbs: list[Layer] = field(default_factory=list)


def png(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.save(out, format="PNG", compress_level=6)
    return out.getvalue()


def _count(mask: Image.Image) -> int:
    return mask.histogram()[255]


def _layer(sprite: Image.Image, alpha: Image.Image) -> Image.Image:
    """The sprite's colours wherever `alpha` shows them and plain nothing elsewhere, so
    a small limb compresses to a small file instead of carrying the whole picture."""
    visible = alpha.point(lambda v: 255 if v > 0 else 0)
    colours = Image.composite(sprite.convert("RGB"), Image.new("RGB", sprite.size, (0, 0, 0)), visible)
    layer = colours.convert("RGBA")
    layer.putalpha(alpha)
    return layer


def cut_out(data: bytes, backdrop: str | None = None) -> Cutout | None:
    """Make the plain background transparent. With `backdrop` (a BACKDROPS name the
    picture was generated on) that colour is removed everywhere. Otherwise the background
    is taken to be light, and only the part connected to the picture's edge is removed,
    so white eyes or a white shirt stay. Returns None when there is no usable figure
    (nothing but background, or no background at all)."""
    try:
        source = Image.open(io.BytesIO(data))
        source.load()
    except Exception:
        return None
    rgba = source.convert("RGBA")
    width, height = rgba.size
    if width < 32 or height < 32:
        return None

    own_alpha = rgba.getchannel("A")
    keyed = _keyed_alpha(rgba, backdrop) if backdrop in BACKDROPS else None
    if keyed is not None:
        alpha, rgba = keyed
    elif own_alpha.getextrema()[0] < 16 and 0.03 < _count(own_alpha.point(lambda v: 255 if v > 40 else 0)) / (width * height) < 0.97:
        alpha = own_alpha  # the picture already has a real transparent background
    else:
        red, green, blue = rgba.convert("RGB").split()
        darkest = ImageChops.darker(ImageChops.darker(red, green), blue)
        light = darkest.point(lambda v: 255 if v >= NEAR_WHITE else 0)

        # Find the edge-connected background on a small copy (fast), then apply it at
        # full size only where the pixel itself is light, which keeps the outline crisp.
        small_size = (max(16, width * 200 // max(width, height)), max(16, height * 200 // max(width, height)))
        small = light.resize(small_size, Image.Resampling.BILINEAR).point(lambda v: 255 if v >= 128 else 0)
        framed = Image.new("L", (small_size[0] + 2, small_size[1] + 2), 255)
        framed.paste(small, (1, 1))
        ImageDraw.floodfill(framed, (0, 0), 128)
        outside = framed.crop((1, 1, small_size[0] + 1, small_size[1] + 1)).point(lambda v: 255 if v == 128 else 0)
        outside = outside.resize((width, height), Image.Resampling.BILINEAR).point(lambda v: 255 if v >= 40 else 0)
        outside = outside.filter(ImageFilter.MaxFilter(5))
        background = ImageChops.multiply(outside, light)
        alpha = ImageChops.invert(background)
        alpha = alpha.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7))  # trim the pale fringe

    solid = alpha.point(lambda v: 255 if v > 40 else 0)
    share = _count(solid) / (width * height)
    box = solid.getbbox()
    if box is None or not 0.02 < share < 0.95:
        return None

    pad = round(max(box[2] - box[0], box[3] - box[1]) * 0.04) + 2
    box = (max(0, box[0] - pad), max(0, box[1] - pad), min(width, box[2] + pad), min(height, box[3] + pad))
    sprite = _layer(rgba, alpha).crop(box)
    factor = min(1.0, SPRITE_EDGE / max(sprite.size))
    if factor < 1.0:
        sprite = sprite.resize((max(1, round(sprite.width * factor)), max(1, round(sprite.height * factor))), Image.Resampling.LANCZOS)
    return Cutout(
        sprite=sprite,
        origin=(box[0] / width, box[1] / height),
        scale=(width * sprite.width / (box[2] - box[0]), height * sprite.height / (box[3] - box[1])),
    )


def _cut_limb(solid: Image.Image, total: int, centre: Point, hint: Point, tip: Point):
    """Returns (limb mask, limb mask with a round root, hinge) or None.

    Starts at the hand or foot and follows the limb inward, re-centring on it at every
    step, until it suddenly widens: that is where it joins the body, and that is the
    hinge. The model's joint is only used as the first direction to walk in, so a
    shoulder reported a little off the drawing does no harm."""
    width, height = solid.size
    reach = max(width, height)

    def on(x: float, y: float) -> bool:
        xi, yi = int(round(x)), int(round(y))
        return 0 <= xi < width and 0 <= yi < height and solid.getpixel((xi, yi)) > 0

    def unit(dx: float, dy: float) -> Point | None:
        size = math.hypot(dx, dy)
        return (dx / size, dy / size) if size > 1e-6 else None

    # The far end must be on the drawing; if the model put it just outside, take the nearest drawn pixel.
    tx, ty = tip
    if not on(tx, ty):
        best = None
        for radius in range(2, int(reach * 0.09), 2):
            for k in range(16):
                x, y = tx + radius * math.cos(k * math.pi / 8), ty + radius * math.sin(k * math.pi / 8)
                if on(x, y):
                    best = (x, y)
                    break
            if best:
                break
        if best is None:
            return None
        tx, ty = best

    span = math.hypot(hint[0] - tx, hint[1] - ty)
    if span < 12:
        return None
    max_scan = reach * 0.3
    step = 2.0

    def section(x: float, y: float, nx: float, ny: float):
        """The drawn run across the limb at (x, y): (left end, right end) distances."""
        if not on(x, y):
            for offset in range(1, 14):  # drifted onto the outline's edge: step back onto the limb
                for sign in (1, -1):
                    if on(x + nx * offset * sign, y + ny * offset * sign):
                        x, y = x + nx * offset * sign, y + ny * offset * sign
                        break
                else:
                    continue
                break
            else:
                return None
        ends = []
        for sign in (1, -1):
            reach_out = 0.0
            while reach_out <= max_scan and on(x + nx * (reach_out + 1) * sign, y + ny * (reach_out + 1) * sign):
                reach_out += 1
            ends.append(reach_out)
        return x, y, ends[0], ends[1]

    x, y = tx, ty
    trail: list[tuple[float, float, float, float, float, float]] = []  # centre x, y, normal x, y, half-widths
    widths: list[float] = []
    travelled = 0.0
    hinge_index = None
    while travelled < span * 1.5 + reach * 0.1:
        target = hint if travelled < span * 0.8 else centre
        heading = unit(target[0] - x, target[1] - y)
        if heading is None:
            break
        if len(trail) >= 6:  # mostly keep going the way the limb has been going
            along = unit(x - trail[-6][0], y - trail[-6][1])
            if along:
                heading = unit(heading[0] * 0.4 + along[0] * 0.6, heading[1] * 0.4 + along[1] * 0.6) or heading
        nx, ny = -heading[1], heading[0]
        x, y = x + heading[0] * step, y + heading[1] * step
        travelled += step
        cross = section(x, y, nx, ny)
        if cross is None:
            break
        sx, sy, a, b = cross
        x, y = sx + nx * (a - b) / 2, sy + ny * (a - b) / 2  # re-centre on the limb
        full = a + b + 1
        if len(widths) >= 8 and travelled >= span * 0.3:
            usual = sorted(widths)[len(widths) * 3 // 10]  # the limb's own thickness (the hand is wider)
            if full > max(usual * 2.1, usual + 10) or max(a, b) >= max_scan:
                hinge_index = len(trail) - 1
                break
        trail.append((x, y, nx, ny, (a + b) / 2 + 1, full))
        widths.append(full)
    if hinge_index is None or hinge_index < 4:
        return None

    # Step back a little from the widening so the slice lies fully on the limb.
    hinge_index = max(3, hinge_index - 2)
    hx, hy, nx, ny, half, _full = trail[hinge_index]
    work = solid.copy()
    ImageDraw.Draw(work).line(
        [(hx + nx * (half + 4), hy + ny * (half + 4)), (hx - nx * (half + 4), hy - ny * (half + 4))], fill=0, width=3
    )
    seed_point = trail[hinge_index // 2]
    seed = (int(round(seed_point[0])), int(round(seed_point[1])))
    if not (0 <= seed[0] < width and 0 <= seed[1] < height) or work.getpixel(seed) == 0:
        return None
    ImageDraw.floodfill(work, seed, 128)
    region = work.point(lambda v: 255 if v == 128 else 0)
    area = _count(region)
    cx, cy = int(round(centre[0])), int(round(centre[1]))
    reaches_body = 0 <= cx < width and 0 <= cy < height and region.getpixel((cx, cy)) > 0
    if reaches_body or not total * 0.003 < area < total * 0.28:
        return None  # the slice did not separate it: leave this limb on the body

    radius = half * 1.2
    root = Image.new("L", (width, height), 0)
    ImageDraw.Draw(root).ellipse([hx - radius, hy - radius, hx + radius, hy + radius], fill=255)
    return region, ImageChops.lighter(region, ImageChops.multiply(root, solid)), (hx, hy)


def build(cutout: Cutout, joints: dict[str, Point] | None) -> Puppet:
    """`joints` maps names (head_top, neck, left_shoulder, ...) to points given as
    fractions of the SOURCE picture. Without joints the puppet is the sprite alone."""
    sprite = cutout.sprite
    puppet = Puppet(sprite=sprite)
    if not joints:
        return puppet
    try:
        points = {name: cutout.to_sprite(float(x), float(y)) for name, (x, y) in joints.items()}
        required = {"neck", *(name for pair in LIMBS.values() for name in pair)}
        if not required <= set(points) or not all(math.isfinite(v) for p in points.values() for v in p):
            return puppet
    except (TypeError, ValueError):
        return puppet

    # "Left" must be the left of the picture; if the model mirrored a pair, put it back.
    for left, right in (("left_shoulder", "right_shoulder"), ("left_hand", "right_hand"), ("left_hip", "right_hip"), ("left_foot", "right_foot")):
        if points[left][0] > points[right][0]:
            points[left], points[right] = points[right], points[left]

    alpha = sprite.getchannel("A")
    solid = alpha.point(lambda v: 255 if v > 40 else 0)
    total = _count(solid)
    hips_y = (points["left_hip"][1] + points["right_hip"][1]) / 2
    centre = ((points["left_shoulder"][0] + points["right_shoulder"][0]) / 2, (points["neck"][1] + hips_y) / 2)

    body_alpha = alpha.copy()
    for name, (joint, end) in LIMBS.items():
        cut = _cut_limb(solid, total, centre, points[joint], points[end])
        if cut is None:
            continue
        region, with_root, hinge = cut
        # Grow both masks by a pixel or two so the limb takes its soft anti-aliased edge
        # with it; otherwise a faint ghost of the limb stays behind on the body.
        body_alpha = ImageChops.subtract(body_alpha, region.filter(ImageFilter.MaxFilter(5)))
        layer = _layer(sprite, ImageChops.multiply(with_root.filter(ImageFilter.MaxFilter(3)), alpha))
        tip = points[end]
        puppet.limbs.append(
            Layer(
                name=name,
                image=layer,
                pivot=(hinge[0] / sprite.width, hinge[1] / sprite.height),
                tip=(min(1.0, max(0.0, tip[0] / sprite.width)), min(1.0, max(0.0, tip[1] / sprite.height))),
            )
        )
    if puppet.limbs:
        puppet.body = _layer(sprite, body_alpha)
    return puppet
