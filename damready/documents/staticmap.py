"""Draw a printable map of the flood area for the PDFs.

WeasyPrint cannot run MapLibre, so maps in the PDFs are drawn here with
Pillow: basemap tiles from the configured XYZ tile server (cached on disk),
then the flood boundary, the dam and the numbered homes and roads at risk,
with a scale bar and north arrow. Without network access (or with
``DAMREADY_PDF_BASEMAP=0``) the map is drawn on a plain background, so a
plan can always be printed.
"""

from __future__ import annotations

import hashlib
import io
import logging
import math
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import requests
from django.conf import settings
from PIL import Image, ImageDraw, ImageFont

from damready import __version__

log = logging.getLogger(__name__)

TILE = 256
FLOOD_FILL = (37, 116, 214, 92)
FLOOD_LINE = (21, 82, 170, 255)
ROAD = (200, 80, 0, 255)
MARKER = (176, 18, 40, 255)
INK = (15, 23, 42, 255)
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


@cache
def _font(size: int):
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


def lonlat_to_pixel(lon: float, lat: float, zoom: int) -> tuple[float, float]:
    lat = max(min(lat, 85.0511), -85.0511)
    scale = TILE * 2**zoom
    x = (lon + 180.0) / 360.0 * scale
    y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2 * scale
    return x, y


def metres_per_pixel(lat: float, zoom: int) -> float:
    return 156543.03392 * math.cos(math.radians(lat)) / 2**zoom


@dataclass
class MapLayers:
    dam: tuple[float, float]
    floods: list  # GEOS MultiPolygons in EPSG:4326
    points: list[tuple[int, float, float]]  # (number, lon, lat)
    lines: list[tuple[int, list[tuple[float, float]]]]  # (number, coords)


class StaticMap:
    def __init__(self, layers: MapLayers, width: int, height: int, *, scale: int = 2, padding: int = 28):
        self.layers = layers
        self.width, self.height = width * scale, height * scale
        self.scale = scale
        self.padding = padding * scale
        self.zoom, self.factor, self.origin = self._fit()

    def _bounds(self) -> tuple[float, float, float, float]:
        xs, ys = [self.layers.dam[0]], [self.layers.dam[1]]
        for flood in self.layers.floods:
            minx, miny, maxx, maxy = flood.extent
            xs += [minx, maxx]
            ys += [miny, maxy]
        for _, lon, lat in self.layers.points:
            xs.append(lon)
            ys.append(lat)
        for _, coords in self.layers.lines:
            xs += [c[0] for c in coords]
            ys += [c[1] for c in coords]
        return min(xs), min(ys), max(xs), max(ys)

    def _fit(self) -> tuple[int, float, tuple[float, float]]:
        """Pick the tile zoom, then a fractional factor so the features fill the frame."""
        minx, miny, maxx, maxy = self._bounds()
        avail_w, avail_h = self.width - 2 * self.padding, self.height - 2 * self.padding
        max_zoom = min(settings.DAMREADY_BASEMAP_MAX_ZOOM, 16)
        zoom, extent = 2, (1.0, 1.0)
        for z in range(max_zoom, 1, -1):
            x0, y1 = lonlat_to_pixel(minx, miny, z)
            x1, y0 = lonlat_to_pixel(maxx, maxy, z)
            extent = (max(x1 - x0, 1.0), max(y1 - y0, 1.0))
            if extent[0] * self.scale <= avail_w and extent[1] * self.scale <= avail_h:
                zoom = z
                break
        stretch = min(avail_w / (extent[0] * self.scale), avail_h / (extent[1] * self.scale))
        factor = self.scale * max(1.0, min(stretch, 1.95))
        cx, cy = lonlat_to_pixel((minx + maxx) / 2, (miny + maxy) / 2, zoom)
        origin = (cx - self.width / (2 * factor), cy - self.height / (2 * factor))
        return zoom, factor, origin

    def project(self, lon: float, lat: float) -> tuple[float, float]:
        x, y = lonlat_to_pixel(lon, lat, self.zoom)
        return (x - self.origin[0]) * self.factor, (y - self.origin[1]) * self.factor

    # -- basemap -----------------------------------------------------------
    def _tile(self, x: int, y: int) -> Image.Image | None:
        url = settings.DAMREADY_BASEMAP_URL.format(z=self.zoom, x=x, y=y)
        cache_dir = Path(settings.DAMREADY_TILE_CACHE_DIR)
        cache_file = cache_dir / f"{hashlib.sha256(url.encode()).hexdigest()}.tile"
        if cache_file.exists():
            try:
                return Image.open(cache_file).convert("RGBA")
            except OSError:
                cache_file.unlink(missing_ok=True)
        response = requests.get(url, timeout=6, headers={"User-Agent": f"Damready/{__version__} (+static maps)"})
        response.raise_for_status()
        image = Image.open(io.BytesIO(response.content)).convert("RGBA")
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_bytes(response.content)
        return image

    def _basemap(self, canvas: Image.Image) -> bool:
        if not settings.DAMREADY_PDF_BASEMAP:
            return False
        ox, oy = self.origin
        w, h = self.width / self.factor, self.height / self.factor
        size = round(TILE * self.factor)
        n = 2**self.zoom
        try:
            for tx in range(int(ox // TILE), int((ox + w) // TILE) + 1):
                for ty in range(int(oy // TILE), int((oy + h) // TILE) + 1):
                    if not 0 <= ty < n:
                        continue
                    tile = self._tile(tx % n, ty)
                    if tile is None:
                        continue
                    tile = tile.resize((size, size), Image.Resampling.LANCZOS)
                    canvas.paste(tile, (round((tx * TILE - ox) * self.factor), round((ty * TILE - oy) * self.factor)))
        except (requests.RequestException, OSError) as exc:
            log.warning("Basemap unavailable, drawing a plain map: %s", exc)
            return False
        return True

    def _plain_background(self, draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle([0, 0, self.width, self.height], fill=(241, 245, 249, 255))
        step = 64 * self.scale
        for x in range(0, self.width, step):
            draw.line([(x, 0), (x, self.height)], fill=(226, 232, 240, 255), width=1)
        for y in range(0, self.height, step):
            draw.line([(0, y), (self.width, y)], fill=(226, 232, 240, 255), width=1)

    # -- overlays ----------------------------------------------------------
    def _draw_floods(self, canvas: Image.Image) -> None:
        overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
        mask = Image.new("L", canvas.size, 0)
        mask_draw = ImageDraw.Draw(mask)
        outline = ImageDraw.Draw(overlay)
        for flood in self.layers.floods:
            for polygon in flood:
                rings = [[self.project(x, y) for x, y in ring.coords] for ring in polygon]
                mask_draw.polygon(rings[0], fill=255)
                for hole in rings[1:]:
                    mask_draw.polygon(hole, fill=0)
                for ring in rings:
                    outline.line([*ring, ring[0]], fill=FLOOD_LINE, width=2 * self.scale, joint="curve")
        fill = Image.new("RGBA", canvas.size, FLOOD_FILL)
        canvas.alpha_composite(Image.composite(fill, Image.new("RGBA", canvas.size, (0, 0, 0, 0)), mask))
        canvas.alpha_composite(overlay)

    def _label(self, draw: ImageDraw.ImageDraw, xy: tuple[float, float], number: int, color) -> None:
        r = 10 * self.scale
        x, y = xy
        draw.ellipse([x - r, y - r, x + r, y + r], fill=color, outline=(255, 255, 255, 255), width=2 * self.scale)
        draw.text((x, y), str(number), fill=(255, 255, 255, 255), font=_font(11 * self.scale), anchor="mm")

    def _draw_features(self, canvas: Image.Image) -> None:
        draw = ImageDraw.Draw(canvas)
        for number, coords in self.layers.lines:
            pts = [self.project(x, y) for x, y in coords]
            if len(pts) > 1:
                draw.line(pts, fill=(255, 255, 255, 230), width=7 * self.scale, joint="curve")
                draw.line(pts, fill=ROAD, width=4 * self.scale, joint="curve")
                mid = pts[len(pts) // 2]
                self._label(draw, mid, number, ROAD)
        for number, lon, lat in self.layers.points:
            self._label(draw, self.project(lon, lat), number, MARKER)
        # the dam
        x, y = self.project(*self.layers.dam)
        s = 11 * self.scale
        draw.polygon([(x, y - s), (x + s, y + s * 0.8), (x - s, y + s * 0.8)], fill=INK, outline=(255, 255, 255, 255))
        font = _font(12 * self.scale)
        draw.text((x + s + 4 * self.scale, y), "DAM", fill=INK, font=font, anchor="lm",
                  stroke_width=3 * self.scale, stroke_fill=(255, 255, 255, 255))  # fmt: skip

    def _draw_furniture(self, canvas: Image.Image, attribution: str) -> None:
        draw = ImageDraw.Draw(canvas)
        s = self.scale
        # scale bar: pick a round distance about a fifth of the width
        lat = self.layers.dam[1]
        mpp = metres_per_pixel(lat, self.zoom) / self.factor
        target = self.width / 5 * mpp
        miles = target / 1609.344
        options = [0.1, 0.25, 0.5, 1, 2, 5, 10, 20, 50]
        choice = min(options, key=lambda o: abs(o - miles))
        length = choice * 1609.344 / mpp
        x0, y0 = 16 * s, self.height - 22 * s
        draw.rectangle([x0 - 6 * s, y0 - 18 * s, x0 + length + 50 * s, y0 + 10 * s], fill=(255, 255, 255, 215))
        draw.line([(x0, y0), (x0 + length, y0)], fill=INK, width=3 * s)
        for x in (x0, x0 + length):
            draw.line([(x, y0 - 6 * s), (x, y0 + 4 * s)], fill=INK, width=2 * s)
        label = f"{choice:g} mile" + ("s" if choice != 1 else "")
        draw.text((x0 + length + 6 * s, y0), label, fill=INK, font=_font(10 * s), anchor="lm")
        # north arrow
        nx, ny = self.width - 26 * s, 20 * s
        draw.polygon([(nx, ny), (nx + 8 * s, ny + 22 * s), (nx, ny + 17 * s), (nx - 8 * s, ny + 22 * s)], fill=INK)
        draw.text((nx, ny + 34 * s), "N", fill=INK, font=_font(11 * s), anchor="mm")
        if attribution:
            font = _font(8 * s)
            text_w = draw.textlength(attribution, font=font)
            draw.rectangle(
                [self.width - text_w - 10 * s, self.height - 14 * s, self.width, self.height], fill=(255, 255, 255, 200)
            )
            draw.text((self.width - 5 * s, self.height - 7 * s), attribution, fill=(51, 65, 85, 255), font=font,
                      anchor="rm")  # fmt: skip

    def render(self) -> bytes:
        canvas = Image.new("RGBA", (self.width, self.height), (255, 255, 255, 255))
        has_basemap = self._basemap(canvas)
        if not has_basemap:
            self._plain_background(ImageDraw.Draw(canvas))
        self._draw_floods(canvas)
        self._draw_features(canvas)
        attribution = settings.DAMREADY_BASEMAP_ATTRIBUTION if has_basemap else "Basemap not available"
        self._draw_furniture(canvas, attribution)
        out = io.BytesIO()
        canvas.convert("RGB").save(out, format="PNG", optimize=True)
        return out.getvalue()


def plan_layers(plan, features: list | None = None) -> MapLayers:
    features = features if features is not None else list(plan.at_risk_features.all())
    points, lines = [], []
    for number, feature in enumerate(features, start=1):
        geom = feature.geom
        if geom.geom_type == "Point":
            points.append((number, geom.x, geom.y))
        elif geom.geom_type == "LineString":
            lines.append((number, list(geom.coords)))
        elif geom.geom_type == "MultiLineString":
            lines.append((number, [c for line in geom.coords for c in line]))
    return MapLayers(
        dam=(plan.dam.longitude, plan.dam.latitude),
        floods=[m.boundary for m in plan.inundation_maps.all()],
        points=points,
        lines=lines,
    )


def render_plan_map(plan, width: int = 720, height: int = 520, *, features: list | None = None) -> bytes:
    return StaticMap(plan_layers(plan, features), width, height).render()
