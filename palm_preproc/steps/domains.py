"""PALM domain rectangle generation (refactor of gen_bounding_rectangle_4.py).

Importable functions used by the palm_preproc pipeline, plus a standalone CLI
(`python -m palm_preproc.domains ...`) that replicates the original script's
behaviour for one-off use.

Improvements over the standalone script:
  * The PARENT domain is derived from the (already snapped) CHILD rectangle
    plus a buffer -- not from the raw input shapefile again. This guarantees
    the parent fully contains the child + buffer.
  * Child/parent nesting alignment: when the parent/child grid-size ratio is
    an integer, the child origin is snapped onto the PARENT grid and the
    child extent (in metres) is forced to a multiple of the parent grid size,
    so the child edges lie exactly on parent grid lines (PALM nesting rule).
  * Topology-aware sizing (procesor_topology_nested.py rules) kept as-is and
    available per-domain.

PALM indexing note: namelist nx/ny are the LAST index, i.e.
    nx = width_pts - 1,  ny = height_pts - 1.
Topology rules operate on cell counts (= width_pts/height_pts here), matching
procesor_topology_nested.py.
"""

import math
from dataclasses import dataclass, asdict

from shapely.geometry import box

from ..log import get_logger

log = get_logger()


class NestingError(RuntimeError):
    """Child/parent nesting geometry violates PALM constraints."""


# ------------------------------
# 1. GRID SIZE HELPERS
# ------------------------------
def snap_up(n, stride):
    """Smallest integer >= n divisible by stride."""
    n = int(math.ceil(n))
    return int(math.ceil(n / stride) * stride)


def _lcm(a, b):
    return abs(a * b) // math.gcd(a, b)


# ------------------------------
# 2. TOPOLOGY RULES (faithful to procesor_topology_nested.py)
# ------------------------------
def npe(n, opt=True):
    """Valid [npe, cells_per_core] pairs for one dimension of n cells.

    Mirrors npe() in procesor_topology_nested.py: n divisible by 4; npe in
    [4, n/4]; cells/core even and > 9. With opt=True, additionally require
    cells/core divisible by 4 (best for multigrid).
    """
    if n % 4 != 0:
        return []
    out = []
    for i in reversed(range(4, n // 4 + 1)):
        if n % i == 0:
            div = n // i
            if div % 2 == 0 and div > 9:
                if opt and div % 4 != 0:
                    continue
                out.append([i, div])
    return out


def valid_pairs(nx, ny, opt=True):
    """Joint (npex, npey) decompositions passing the parent-domain
    constraints: per-core aspect ratio in (0.5, 2.0) and even total cores.
    Returns list of (npex, npey, cells_x, cells_y)."""
    pairs = []
    for (ix, cx) in npe(nx, opt):
        for (iy, cy) in npe(ny, opt):
            ratio = cx / cy
            if not (0.499 < ratio < 2.001):
                continue
            if (ix * iy) % 2 != 0:
                continue
            pairs.append((ix, iy, cx, cy))
    return pairs


def joint_topology_score(nx, ny, opt=True):
    """Number of valid joint decompositions for (nx, ny). More = more flexible."""
    return len(valid_pairs(nx, ny, opt))


def best_palm_grid(width_pts, height_pts, stride, max_overhead=0.10, opt=True):
    """Pick (width_pts, height_pts) maximising joint decomposition flexibility.

    Both axes are snapped up to multiples of `stride` and searched within
    +max_overhead of their minimum size. Ties break toward smaller total size,
    then toward the more square domain. Falls back to the simple snap when no
    decomposable pair exists in the window.
    Returns (width_pts, height_pts, joint_score).
    """
    def axis_candidates(n_pts):
        base = snap_up(n_pts, stride)
        limit = n_pts * (1 + max_overhead)
        cands, c = [], base
        while c <= limit:
            cands.append(c)
            c += stride
        return cands or [base]

    best = None  # (key, w, h, score)
    for w in axis_candidates(width_pts):
        for h in axis_candidates(height_pts):
            score = joint_topology_score(w, h, opt)
            key = (score, -(w + h), -abs(w - h))
            if best is None or key > best[0]:
                best = (key, w, h, score)

    if best is None or best[3] == 0:
        w = snap_up(width_pts, stride)
        h = snap_up(height_pts, stride)
        return w, h, joint_topology_score(w, h, opt)
    return best[1], best[2], best[3]


def solid_outline(geom, gap):
    """The area a layer covers, as an area of interest: the geometry with
    its interior holes filled and gaps narrower than `gap` bridged (a
    morphological closing with square joins, so corners stay sharp).

    A landcover that leaves building footprints out, or whose parcels were
    digitised with small gaps between them, dissolves to a polygon full of
    holes. Inside a hole raw data won: raw roofs survived next to the
    user's own, and user building heights were ignored exactly under the
    buildings. The outline never shrinks below `geom`."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    if geom.is_empty or geom.area <= 0:
        return geom
    closed = geom
    if gap > 0:
        closed = (geom.buffer(gap / 2, join_style="mitre")
                  .buffer(-gap / 2, join_style="mitre"))
    closed = unary_union([closed, geom])
    parts = getattr(closed, "geoms", [closed])
    return unary_union([Polygon(p.exterior) for p in parts
                        if p.geom_type == "Polygon" and not p.is_empty])


# ------------------------------
# 3. DOMAIN SPEC
# ------------------------------
@dataclass
class DomainSpec:
    """Fully snapped PALM domain rectangle in the aligned CRS."""
    name: str            # "child" / "parent"
    crs: str             # aligned CRS, e.g. "EPSG:32633"
    grid_size: float     # metres per grid point
    origin_x: float      # SW corner (snapped)
    origin_y: float
    width_pts: int
    height_pts: int
    joint_score: int = -1   # topology score (-1 = not evaluated)

    # -- derived -----------------------------------------------------------
    @property
    def width_m(self):
        return self.width_pts * self.grid_size

    @property
    def height_m(self):
        return self.height_pts * self.grid_size

    @property
    def maxx(self):
        return self.origin_x + self.width_m

    @property
    def maxy(self):
        return self.origin_y + self.height_m

    @property
    def nx(self):
        return self.width_pts - 1

    @property
    def ny(self):
        return self.height_pts - 1

    def rectangle(self):
        return box(self.origin_x, self.origin_y, self.maxx, self.maxy)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d):
        return cls(**d)

    def to_gdf(self, output_crs=None):
        """GeoDataFrame with the same attribute table as gen_bounding_rectangle."""
        import geopandas as gpd
        gdf = gpd.GeoDataFrame(
            {
                "id":         [1],
                "name":       [self.name],
                "grid_size":  [self.grid_size],
                "width_m":    [self.width_m],
                "height_m":   [self.height_m],
                "width_pts":  [self.width_pts],
                "height_pts": [self.height_pts],
                "nx":         [self.nx],
                "ny":         [self.ny],
                "origin_x":   [self.origin_x],   # aligned-CRS SW corner
                "origin_y":   [self.origin_y],
            },
            geometry=[self.rectangle()],
            crs=self.crs,
        )
        if output_crs is not None and str(output_crs) != str(self.crs):
            # The result is a rotated quadrilateral: never take its
            # .total_bounds downstream.
            log.debug(f"[domains] {self.name}: rectangle reprojected to "
                      f"{output_crs}")
            gdf = gdf.to_crs(output_crs)
        return gdf


# ------------------------------
# 4. SIZING / SNAPPING CORE
# ------------------------------
def _size_axes(width_pts, height_pts, stride, dcfg):
    """Snap both axes, optionally topology-aware. Returns (w, h, score)."""
    if dcfg.get("optimize_topology"):
        w, h, score = best_palm_grid(
            width_pts, height_pts, stride,
            dcfg.get("topology_max_overhead", 0.10),
            dcfg.get("topology_opt", True),
        )
        base_w = snap_up(width_pts, stride)
        base_h = snap_up(height_pts, stride)
        base_score = joint_topology_score(base_w, base_h, dcfg.get("topology_opt", True))
        log.debug(f"[domains] topology-aware sizing: baseline {base_w}x{base_h} "
                 f"(score {base_score}) -> chosen {w}x{h} (score {score})")
        pairs = valid_pairs(w, h, dcfg.get("topology_opt", True))
        if pairs:
            ex = max(pairs, key=lambda p: p[0] * p[1])
            log.debug(f"[domains] sample decomposition: npex={ex[0]} npey={ex[1]} "
                     f"(cores={ex[0]*ex[1]}, cells/core={ex[2]}x{ex[3]})")
        return w, h, score
    w = snap_up(width_pts, stride)
    h = snap_up(height_pts, stride)
    return w, h, -1


def make_child_spec(bounds, child_cfg, aligned_crs, parent_grid_size=None,
                    align_to_parent=True, interactive_override=None):
    """Child domain rectangle from input bounds (minx, miny, maxx, maxy).

    The origin is floored onto the alignment grid (the parent grid when
    alignment is on, else the child grid) just west/south of the buffered
    input, the size is snapped up from there so the input is always fully
    covered, and any slack is then split between the two sides in whole
    alignment steps so the rectangle stays centred on the input.
    """
    dx = float(child_cfg["grid_size"])
    buffer = float(child_cfg.get("buffer", 0.0))
    stride = 1 << int(child_cfg.get("min_power", 3))

    # Nesting alignment: child extent must be a multiple of the parent grid
    # size, i.e. width_pts divisible by the (integer) grid ratio.
    align_grid = dx
    if align_to_parent and parent_grid_size:
        ratio = parent_grid_size / dx
        if abs(ratio - round(ratio)) < 1e-9:
            stride = _lcm(stride, int(round(ratio)))
            align_grid = parent_grid_size
        else:
            log.warning(f"[domains] child: parent/child grid ratio {ratio:g} "
                        f"is not an integer - alignment skipped.")

    minx, miny, maxx, maxy = bounds
    log.debug(f"[domains] child: input bounds {maxx-minx:.1f} x {maxy-miny:.1f} m, "
             f"buffer {buffer:g} m/side, grid {dx:g} m, stride {stride} pts")

    # The lattice origin just west/south of the buffered input, and the
    # points needed from there to its east/north edge. Sizing from the
    # floored origin (not from the input width) is what guarantees
    # coverage: the old centre-then-floor placement could shift the
    # rectangle up to one alignment step west/south and leave that strip
    # of the input outside the child.
    lo_x = math.floor(round((minx - buffer) / align_grid, 9)) * align_grid
    lo_y = math.floor(round((miny - buffer) / align_grid, 9)) * align_grid
    need_x = round((maxx + buffer - lo_x) / dx, 6)
    need_y = round((maxy + buffer - lo_y) / dx, 6)

    w_pts, h_pts, score = _size_axes(need_x, need_y, stride, child_cfg)

    # Remark: the user decides whether an optimization-grown child is
    # accepted (interactive sessions only; batch runs proceed and say so).
    if child_cfg.get("optimize_topology") and child_cfg.get("confirm_optimized", True):
        base_w = snap_up(need_x, stride)
        base_h = snap_up(need_y, stride)
        if (w_pts, h_pts) != (base_w, base_h):
            w_pts, h_pts, score = _confirm_optimized_child(
                (w_pts, h_pts, score), (base_w, base_h),
                child_cfg, interactive_override)

    # Centre: move the origin west/south in whole lattice steps (so it
    # stays EXACTLY on the lattice: integer index * align_grid, rounded),
    # choosing the step count that best equalises the two margins without
    # uncovering the far side.
    def centred(lo, edge, need, pts):
        slack = (pts - need) * dx          # spare metres beyond the far edge
        near = edge - lo                   # margin already on the near side
        steps = round((slack - near) / (2 * align_grid))
        steps = min(max(steps, 0), math.floor(round(slack / align_grid, 9)))
        return round(lo - steps * align_grid, 6)

    ox = centred(lo_x, minx - buffer, need_x, w_pts)
    oy = centred(lo_y, miny - buffer, need_y, h_pts)

    spec = DomainSpec("child", str(aligned_crs), dx, ox, oy, w_pts, h_pts, score)
    _log_spec(spec)
    return spec


def _confirm_optimized_child(chosen, baseline, child_cfg, interactive_override):
    import sys
    w, h, score = chosen
    bw, bh = baseline
    bscore = joint_topology_score(bw, bh, child_cfg.get("topology_opt", True))
    log.info(f"[domains] child: topology optimization grew it {bw}x{bh} -> "
             f"{w}x{h} pts (score {bscore} -> {score})")
    interactive = (interactive_override if interactive_override is not None
                   else sys.stdin.isatty())
    if not interactive:
        # domains.child.optimize_topology: false keeps the baseline.
        log.info(f"[domains] child: optimized size {w}x{h} auto-accepted "
                 f"(non-interactive)")
        return chosen
    while True:
        try:
            raw = input(f"Proceed with the optimized child {w}x{h} instead "
                        f"of the baseline {bw}x{bh}? [Y/n]: ").strip().lower()
        except EOFError:
            return chosen
        if raw in ("", "y", "yes"):
            return chosen
        if raw in ("n", "no"):
            log.info(f"[domains] child: using the baseline size {bw}x{bh}")
            return bw, bh, bscore
        log.warning(f"Invalid answer '{raw}'; y or n.")


def make_parent_spec(child, parent_cfg, aligned_crs, strict=True):
    """Parent domain: child rectangle + buffer, snapped to the parent grid
    and centred on the child.

    Origin is floored (SW) to the parent grid below (child SW - buffer); the
    size is snapped up from there, so containment of child+buffer is
    guaranteed. The slack the size snapping (and topology optimisation)
    adds beyond the east/north edge is then split between both sides in
    whole parent grid steps, so the margins around the child are equal to
    within one parent grid step and never fall below the buffer. Moving
    the origin by whole steps keeps the child offset from the parent
    origin an exact multiple of the parent grid size.
    """
    dx = float(parent_cfg["grid_size"])
    buffer = float(parent_cfg.get("buffer", 0.0))
    stride = 1 << int(parent_cfg.get("min_power", 3))

    ox = round(math.floor((child.origin_x - buffer) / dx) * dx, 6)
    oy = round(math.floor((child.origin_y - buffer) / dx) * dx, 6)
    req_w_pts = (child.maxx + buffer - ox) / dx
    req_h_pts = (child.maxy + buffer - oy) / dx
    log.debug(f"[domains] parent: buffer {buffer:g} m around child, grid {dx:g} m, "
             f"stride {stride} pts")

    w_pts, h_pts, score = _size_axes(req_w_pts, req_h_pts, stride, parent_cfg)

    # Centre on the child: move the origin west/south in whole parent
    # steps, the count that best equalises the near and far margins
    # without letting the far one drop below the buffer.
    def centred(lo, c_lo, c_hi, pts):
        near = c_lo - lo                       # >= buffer by the floor
        far = lo + pts * dx - c_hi             # >= buffer by the sizing
        steps = round((far - near) / (2 * dx))
        steps = min(max(steps, 0), math.floor(round((far - buffer) / dx, 9)))
        return round(lo - steps * dx, 6)

    ox = centred(ox, child.origin_x, child.maxx, w_pts)
    oy = centred(oy, child.origin_y, child.maxy, h_pts)

    spec = DomainSpec("parent", str(aligned_crs), dx, ox, oy, w_pts, h_pts, score)
    _log_spec(spec)
    check_nesting(child, spec, strict=strict)
    return spec


def _log_spec(s):
    log.info(f"[domains] {s.name}: {s.width_pts} x {s.height_pts} pts @ {s.grid_size:g} m, "
             f"PALM nx={s.nx} ny={s.ny}, origin ({s.origin_x:.2f}, {s.origin_y:.2f})")


def check_nesting(child, parent, strict=True, tol=1e-6):
    """Validate PALM nesting geometry: containment, and child origin offset
    and extent EXACTLY on the parent lattice (within `tol` metres).

    With strict=True (default) any violation raises NestingError so the
    pipeline fails loudly instead of producing a static driver whose content
    is displaced sub-grid from where PALM will place the nest. Set
    domains.strict_nesting: false in the config to downgrade to warnings
    (only sensible for deliberately non-nested setups).
    """
    problems = []
    if not (parent.origin_x <= child.origin_x and parent.origin_y <= child.origin_y
            and child.maxx <= parent.maxx and child.maxy <= parent.maxy):
        problems.append("child rectangle not contained in parent")
    for label, off in (("x", child.origin_x - parent.origin_x),
                       ("y", child.origin_y - parent.origin_y)):
        residual = abs(off / parent.grid_size - round(off / parent.grid_size))
        if residual * parent.grid_size > tol:
            problems.append(
                f"child origin offset in {label} ({off:.6f} m) is off the "
                f"parent lattice ({parent.grid_size:g} m) by "
                f"{residual * parent.grid_size:.6f} m")
    for label, ext in (("width", child.width_m), ("height", child.height_m)):
        residual = abs(ext / parent.grid_size - round(ext / parent.grid_size))
        if residual * parent.grid_size > tol:
            problems.append(
                f"child {label} ({ext:.6f} m) is not a multiple of the "
                f"parent grid ({parent.grid_size:g} m)")
    if not problems:
        log.debug("[domains] nesting: child aligns with the parent grid")
        return
    for p in problems:
        log.error(f"[domains] nesting: {p}")
    if strict:
        raise NestingError(
            "Nesting geometry invalid: " + "; ".join(problems) +
            ". The child static driver would be displaced relative to the "
            "nest position PALM derives from domain_layouts. Fix the domain "
            "configuration (or set domains.strict_nesting: false to only "
            "warn)."
        )
    log.warning("[domains] nesting: continuing anyway (strict_nesting: "
                "false).")


# ------------------------------
# 5. STANDALONE CLI (replacement for gen_bounding_rectangle_4.py)
# ------------------------------
def _cli():
    import argparse
    import sys
    import geopandas as gpd

    p = argparse.ArgumentParser(
        description="Create a UTM-aligned, PALM-snapped bounding rectangle "
                    "from a shapefile (standalone gen_bounding_rectangle).")
    p.add_argument("input", help="input shapefile")
    p.add_argument("output", help="output shapefile")
    p.add_argument("--aligned-crs", default="EPSG:32633")
    p.add_argument("--output-crs", default=None,
                   help="CRS of the written rectangle (default: aligned CRS)")
    p.add_argument("--grid-size", type=float, default=1.0)
    p.add_argument("--buffer", type=float, default=0.0)
    p.add_argument("--min-power", type=int, default=3)
    p.add_argument("--optimize-topology", action="store_true")
    p.add_argument("--max-overhead", type=float, default=0.10)
    p.add_argument("--no-opt", action="store_true",
                   help="drop the cells/core %% 4 == 0 requirement")
    a = p.parse_args()

    from ..log import setup_logging
    setup_logging()

    gdf = gpd.read_file(a.input)
    if gdf.crs is None:
        log.error("Input has no CRS."); sys.exit(1)
    bounds = gdf.to_crs(a.aligned_crs).total_bounds

    dcfg = {
        "grid_size": a.grid_size, "buffer": a.buffer, "min_power": a.min_power,
        "optimize_topology": a.optimize_topology,
        "topology_max_overhead": a.max_overhead, "topology_opt": not a.no_opt,
    }
    spec = make_child_spec(bounds, dcfg, a.aligned_crs, align_to_parent=False)
    out_gdf = spec.to_gdf(a.output_crs or a.aligned_crs)
    from pathlib import Path
    Path(a.output).parent.mkdir(parents=True, exist_ok=True)
    out_gdf.to_file(a.output)
    log.info(f"[domains] wrote {a.output}")


if __name__ == "__main__":
    _cli()
