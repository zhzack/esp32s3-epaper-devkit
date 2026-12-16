"""Post-fill GND copper-pour connectivity repair for the 2-layer devkit PCB.

After ZONE_FILLER runs, each GND pour (F.Cu / B.Cu) is split by signal copper into
many islands. Islands are electrically tied together only through GND vias and PTH GND
pads. This module:

  1. removes orphan GND vias that sit in no pour island and touch no GND track
     (they are dangling copper that would be flagged by DRC),
  2. finds every GND island group that is NOT connected to the main GND plane,
  3. drops a 0.60/0.30 mm stitching via at a point that lies fully inside a
     disconnected island AND inside a main-plane island on the opposite layer,
     respecting hole-to-hole / hole-to-copper clearance,
  4. refills and repeats until everything is one connected GND net.
"""

from __future__ import annotations

import heapq
import math
from typing import Dict, List, Optional, Set, Tuple

import pcbnew

VIA_DIA = 0.60
VIA_DRILL = 0.30
TRACK_W = 0.18
MIN_CLR = 0.22       # > 0.20 mm default netclass clearance
MIN_HOLE_GAP = 0.30  # edge-to-edge between drills (project rule is 0.25 mm)
MIN_HOLE_CU = 0.28   # copper edge to non-GND / NPTH hole (project rule is 0.25 mm)


def _collect_islands(board: pcbnew.BOARD):
    """Return list of (layer_id, SHAPE_POLY_SET, outline_idx) for every GND fill island."""
    islands = []
    for z in board.Zones():
        if z.GetIsRuleArea() or z.GetNetname() != "GND":
            continue
        lyr = z.GetLayer()
        polys = z.GetFilledPolysList(lyr)
        for i in range(polys.OutlineCount()):
            islands.append((lyr, polys, i))
    return islands


def _inside(isl, pt: pcbnew.VECTOR2I) -> bool:
    _, polys, idx = isl
    return polys.Contains(pt, idx)


def _hits(islands, pt: pcbnew.VECTOR2I, layer: int) -> List[int]:
    return [k for k, isl in enumerate(islands) if isl[0] == layer and _inside(isl, pt)]


def _circle_inside(isl, cx_mm: float, cy_mm: float, r_mm: float) -> bool:
    for k in range(12):
        a = 2 * math.pi * k / 12
        p = pcbnew.VECTOR2I(
            pcbnew.FromMM(cx_mm + r_mm * math.cos(a)),
            pcbnew.FromMM(cy_mm + r_mm * math.sin(a)),
        )
        if not _inside(isl, p):
            return False
    return _inside(isl, pcbnew.VECTOR2I(pcbnew.FromMM(cx_mm), pcbnew.FromMM(cy_mm)))


def _drills(board: pcbnew.BOARD) -> List[Tuple[float, float, float]]:
    out = []
    for t in board.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            p = t.GetPosition()
            out.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), pcbnew.ToMM(t.GetDrillValue()) / 2.0))
    for fp in board.GetFootprints():
        for pad in fp.Pads():
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                p = pad.GetPosition()
                d = pad.GetDrillSize()
                out.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), max(pcbnew.ToMM(d.x), pcbnew.ToMM(d.y)) / 2.0))
    return out


def _hole_ok(drills, x: float, y: float) -> bool:
    for dx, dy, dr in drills:
        if math.hypot(dx - x, dy - y) - dr - VIA_DRILL / 2.0 < MIN_HOLE_GAP:
            return False
    return True


def _remove_orphan_vias(board: pcbnew.BOARD, islands) -> int:
    gnd_tracks = [
        t for t in board.GetTracks()
        if not isinstance(t, pcbnew.PCB_VIA) and t.GetNetname() == "GND"
    ]
    removed = 0
    for v in list(board.GetTracks()):
        if not isinstance(v, pcbnew.PCB_VIA) or v.GetNetname() != "GND":
            continue
        pos = v.GetPosition()
        if _hits(islands, pos, pcbnew.F_Cu) or _hits(islands, pos, pcbnew.B_Cu):
            continue
        touched = False
        for t in gnd_tracks:
            for ep in (t.GetStart(), t.GetEnd()):
                if abs(ep.x - pos.x) <= 1000 and abs(ep.y - pos.y) <= 1000:
                    touched = True
        if not touched:
            board.Remove(v)
            removed += 1
    return removed


def _pt_seg_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    if dx == 0.0 and dy == 0.0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _collect_non_gnd_obstacles(board: pcbnew.BOARD):
    """Collect exact non-GND copper obstacles (segments/circles) and all drills."""
    segs: Dict[int, List[Tuple[float, float, float, float, float]]] = {pcbnew.F_Cu: [], pcbnew.B_Cu: []}
    rects: Dict[int, List[Tuple[float, float, float, float]]] = {pcbnew.F_Cu: [], pcbnew.B_Cu: []}
    non_gnd_holes: List[Tuple[float, float, float]] = []
    all_holes: List[Tuple[float, float, float]] = []

    for t in board.GetTracks():
        is_gnd = t.GetNetname() == "GND"
        if isinstance(t, pcbnew.PCB_VIA):
            p = t.GetPosition()
            x, y = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
            dr = pcbnew.ToMM(t.GetDrillValue()) / 2.0
            all_holes.append((x, y, dr))
            if not is_gnd:
                non_gnd_holes.append((x, y, dr))
                r = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2.0
                segs[pcbnew.F_Cu].append((x, y, x, y, r))
                segs[pcbnew.B_Cu].append((x, y, x, y, r))
        elif not is_gnd:
            lyr = t.GetLayer()
            if lyr in segs:
                p1, p2 = t.GetStart(), t.GetEnd()
                r = pcbnew.ToMM(t.GetWidth()) / 2.0
                segs[lyr].append((pcbnew.ToMM(p1.x), pcbnew.ToMM(p1.y), pcbnew.ToMM(p2.x), pcbnew.ToMM(p2.y), r))

    for fp in board.GetFootprints():
        for pad in fp.Pads():
            is_gnd = pad.GetNetname() == "GND"
            is_hole = pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH)
            if is_hole:
                p = pad.GetPosition()
                d = pad.GetDrillSize()
                dr = max(pcbnew.ToMM(d.x), pcbnew.ToMM(d.y)) / 2.0
                hx, hy = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
                all_holes.append((hx, hy, dr))
                if not is_gnd or pad.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    non_gnd_holes.append((hx, hy, dr))
            if not is_gnd:
                bb = pad.GetBoundingBox()
                x0, y0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
                x1, y1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
                for lyr in (pcbnew.F_Cu, pcbnew.B_Cu):
                    if pad.IsOnLayer(lyr):
                        rects[lyr].append((x0, y0, x1, y1))

    return segs, rects, non_gnd_holes, all_holes


def _bridge_group_astar(
    board: pcbnew.BOARD,
    islands,
    members: List[int],
    main_islands: List[int],
    gnd_ni: pcbnew.NETINFO_ITEM,
    grid: float = 0.15,
    track_w: float = TRACK_W,
    min_clr: float = MIN_CLR,
    diag: bool = False,
    margin_mm: float = 14.0,
    max_exp: int = 45000,
) -> bool:
    """Route a short, 100%-DRC-clean 2-layer GND jumper + via(s) from a disconnected island group to main GND."""
    GRID = grid
    segs, rects, non_gnd_holes, all_holes = _collect_non_gnd_obstacles(board)

    # Bounding search window around the disconnected group
    min_x, min_y, max_x, max_y = 999.0, 999.0, -999.0, -999.0
    for k in members:
        bb = islands[k][1].Outline(islands[k][2]).BBox()
        min_x = min(min_x, pcbnew.ToMM(bb.GetLeft()))
        min_y = min(min_y, pcbnew.ToMM(bb.GetTop()))
        max_x = max(max_x, pcbnew.ToMM(bb.GetRight()))
        max_y = max(max_y, pcbnew.ToMM(bb.GetBottom()))

    wx0 = max(1.0, min_x - margin_mm)
    wy0 = max(1.0, min_y - margin_mm)
    wx1 = min(73.2, max_x + margin_mm)
    wy1 = min(49.0, max_y + margin_mm)
    nx = int(math.ceil((wx1 - wx0) / GRID)) + 1
    ny = int(math.ceil((wy1 - wy0) / GRID)) + 1

    # Filter obstacles to window + 2 mm
    pad_w = 2.0
    w_segs = {
        lyr: [s for s in segs[lyr] if max(s[0], s[2]) + s[4] >= wx0 - pad_w and min(s[0], s[2]) - s[4] <= wx1 + pad_w
              and max(s[1], s[3]) + s[4] >= wy0 - pad_w and min(s[1], s[3]) - s[4] <= wy1 + pad_w]
        for lyr in (pcbnew.F_Cu, pcbnew.B_Cu)
    }
    w_rects = {
        lyr: [r for r in rects[lyr] if r[2] >= wx0 - pad_w and r[0] <= wx1 + pad_w
              and r[3] >= wy0 - pad_w and r[1] <= wy1 + pad_w]
        for lyr in (pcbnew.F_Cu, pcbnew.B_Cu)
    }
    w_nholes = [h for h in non_gnd_holes if wx0 - pad_w <= h[0] + h[2] and h[0] - h[2] <= wx1 + pad_w
                and wy0 - pad_w <= h[1] + h[2] and h[1] - h[2] <= wy1 + pad_w]
    w_aholes = [h for h in all_holes if wx0 - pad_w <= h[0] + h[2] and h[0] - h[2] <= wx1 + pad_w
                and wy0 - pad_w <= h[1] + h[2] and h[1] - h[2] <= wy1 + pad_w]

    def g2mm(gx: int, gy: int) -> Tuple[float, float]:
        return wx0 + gx * GRID, wy0 + gy * GRID

    def pt_clear(lyr: int, x: float, y: float, cu_rad: float, is_via: bool) -> bool:
        req = cu_rad + min_clr
        for x1, y1, x2, y2, r in w_segs[lyr]:
            if _pt_seg_dist(x, y, x1, y1, x2, y2) < r + req:
                return False
        for rx0, ry0, rx1, ry1 in w_rects[lyr]:
            dx = max(rx0 - x, 0.0, x - rx1)
            dy = max(ry0 - y, 0.0, y - ry1)
            if math.hypot(dx, dy) < req:
                return False
        h_cu_req = cu_rad + MIN_HOLE_CU
        for hx, hy, dr in w_nholes:
            if math.hypot(x - hx, y - hy) < dr + h_cu_req:
                return False
        if is_via:
            h_dr_req = VIA_DRILL / 2.0 + MIN_HOLE_GAP
            for hx, hy, dr in w_aholes:
                if math.hypot(x - hx, y - hy) < dr + h_dr_req:
                    return False
        return True

    # Cache clearance & main-island membership lazily during Dijkstra
    trk_ok_cache: Dict[Tuple[int, int, int], bool] = {}
    via_ok_cache: Dict[Tuple[int, int], bool] = {}
    goal_cache: Dict[Tuple[int, int, int], bool] = {}

    main_by_lyr = {
        pcbnew.F_Cu: [m for m in main_islands if islands[m][0] == pcbnew.F_Cu],
        pcbnew.B_Cu: [m for m in main_islands if islands[m][0] == pcbnew.B_Cu],
    }

    def trk_ok(l_idx: int, gx: int, gy: int) -> bool:
        key = (l_idx, gx, gy)
        res = trk_ok_cache.get(key)
        if res is None:
            lyr = pcbnew.F_Cu if l_idx == 0 else pcbnew.B_Cu
            x, y = g2mm(gx, gy)
            res = pt_clear(lyr, x, y, track_w / 2.0, False)
            trk_ok_cache[key] = res
        return res

    def via_ok(gx: int, gy: int) -> bool:
        key = (gx, gy)
        res = via_ok_cache.get(key)
        if res is None:
            x, y = g2mm(gx, gy)
            res = pt_clear(pcbnew.F_Cu, x, y, VIA_DIA / 2.0, True) and pt_clear(pcbnew.B_Cu, x, y, VIA_DIA / 2.0, True)
            via_ok_cache[key] = res
        return res

    def is_goal(l_idx: int, gx: int, gy: int) -> bool:
        key = (l_idx, gx, gy)
        res = goal_cache.get(key)
        if res is None:
            lyr = pcbnew.F_Cu if l_idx == 0 else pcbnew.B_Cu
            x, y = g2mm(gx, gy)
            pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
            res = any(_inside(islands[m], pt) for m in main_by_lyr[lyr])
            goal_cache[key] = res
        return res

    # Seed Dijkstra from all clear grid cells inside the disconnected island(s)
    pq: List[Tuple[float, int, int, int]] = []
    best_g: Dict[Tuple[int, int, int], float] = {}
    parent: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
    for k in members:
        lyr, polys, idx = islands[k]
        l_idx = 0 if lyr == pcbnew.F_Cu else 1
        bb = polys.Outline(idx).BBox()
        gx0 = max(1, int(math.floor((pcbnew.ToMM(bb.GetLeft()) - wx0) / GRID)))
        gx1 = min(nx - 2, int(math.ceil((pcbnew.ToMM(bb.GetRight()) - wx0) / GRID)))
        gy0 = max(1, int(math.floor((pcbnew.ToMM(bb.GetTop()) - wy0) / GRID)))
        gy1 = min(ny - 2, int(math.ceil((pcbnew.ToMM(bb.GetBottom()) - wy0) / GRID)))
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                x, y = g2mm(gx, gy)
                pt = pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))
                if _inside(islands[k], pt) and trk_ok(l_idx, gx, gy):
                    st = (l_idx, gx, gy)
                    best_g[st] = 0.0
                    heapq.heappush(pq, (0.0, l_idx, gx, gy))

    dirs = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0))
    if diag:
        dirs = dirs + ((1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414))

    found = None
    exp = 0
    while pq and exp < max_exp:
        gcost, l_idx, gx, gy = heapq.heappop(pq)
        st = (l_idx, gx, gy)
        if gcost > best_g.get(st, 1e18):
            continue
        if gcost > 0.0 and is_goal(l_idx, gx, gy):
            found = st
            break
        exp += 1

        for dx, dy, step_c in dirs:
            ngx, ngy = gx + dx, gy + dy
            if not (1 <= ngx < nx - 1 and 1 <= ngy < ny - 1):
                continue
            if not trk_ok(l_idx, ngx, ngy):
                continue
            ng = gcost + step_c
            nst = (l_idx, ngx, ngy)
            if ng < best_g.get(nst, 1e18):
                best_g[nst] = ng
                parent[nst] = st
                heapq.heappush(pq, (ng, l_idx, ngx, ngy))

        if via_ok(gx, gy):
            other = 1 - l_idx
            ng = gcost + 4.0
            nst = (other, gx, gy)
            if ng < best_g.get(nst, 1e18):
                best_g[nst] = ng
                parent[nst] = st
                heapq.heappush(pq, (ng, other, gx, gy))

    if found is None:
        return False

    path: List[Tuple[int, int, int]] = []
    cur = found
    while cur in parent:
        path.append(cur)
        cur = parent[cur]
    path.append(cur)
    path.reverse()

    def g2kpt(gx: int, gy: int) -> pcbnew.VECTOR2I:
        x, y = g2mm(gx, gy)
        return pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))

    for a, b_pt in zip(path, path[1:]):
        if a[0] != b_pt[0]:
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(g2kpt(a[1], a[2]))
            via.SetWidth(pcbnew.FromMM(VIA_DIA))
            via.SetDrill(pcbnew.FromMM(VIA_DRILL))
            via.SetNet(gnd_ni)
            board.Add(via)
        else:
            trk = pcbnew.PCB_TRACK(board)
            trk.SetLayer(pcbnew.F_Cu if a[0] == 0 else pcbnew.B_Cu)
            trk.SetWidth(pcbnew.FromMM(track_w))
            trk.SetNet(gnd_ni)
            trk.SetStart(g2kpt(a[1], a[2]))
            trk.SetEnd(g2kpt(b_pt[1], b_pt[2]))
            board.Add(trk)
    return True


def ensure_gnd_connected(board: pcbnew.BOARD, max_passes: int = 12, verbose: bool = True) -> bool:
    """Make every GND pour island part of one connected net. Returns True on success."""
    gnd_ni = board.FindNet("GND")
    for pass_idx in range(max_passes):
        islands = _collect_islands(board)
        removed = _remove_orphan_vias(board, islands)
        if removed:
            if verbose:
                print(f"GND fix pass {pass_idx + 1}: removed {removed} orphan GND via(s).", flush=True)
            pcbnew.ZONE_FILLER(board).Fill(board.Zones())
            islands = _collect_islands(board)

        n = len(islands)
        parent = list(range(n))

        def find(a: int) -> int:
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[ra] = rb

        links = [t.GetPosition() for t in board.GetTracks()
                 if isinstance(t, pcbnew.PCB_VIA) and t.GetNetname() == "GND"]
        for fp in board.GetFootprints():
            for pad in fp.Pads():
                if pad.GetNetname() == "GND" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                    links.append(pad.GetPosition())
        for pt in links:
            hf, hb = _hits(islands, pt, pcbnew.F_Cu), _hits(islands, pt, pcbnew.B_Cu)
            if hf and hb:
                union(hf[0], hb[0])

        # Also link same-layer islands joined by a GND track
        for t in board.GetTracks():
            if not isinstance(t, pcbnew.PCB_VIA) and t.GetNetname() == "GND":
                lyr = t.GetLayer()
                h1 = _hits(islands, t.GetStart(), lyr)
                h2 = _hits(islands, t.GetEnd(), lyr)
                if h1 and h2:
                    union(h1[0], h2[0])

        def area(k: int) -> float:
            return islands[k][1].Outline(islands[k][2]).Area()

        main_root = find(max(range(n), key=area))
        bad = [k for k in range(n) if find(k) != main_root]
        if not bad:
            if verbose:
                print(f"GND zone connectivity verified: {n} islands, all in one net.", flush=True)
            return True

        drills = _drills(board)
        placed = 0
        bridged = 0
        comps: Dict[int, List[int]] = {}
        for k in bad:
            comps.setdefault(find(k), []).append(k)
        main_islands = [m for m in range(n) if find(m) == main_root]

        for root, members in comps.items():
            done = False
            for prefer_main in (True, False):
                for radius in (0.45, 0.38, 0.33, 0.31):
                    for k in sorted(members, key=area, reverse=True):
                        lyr, polys, idx = islands[k]
                        other = pcbnew.B_Cu if lyr == pcbnew.F_Cu else pcbnew.F_Cu
                        if prefer_main:
                            targets = [m for m in range(n) if islands[m][0] == other and find(m) == main_root]
                        else:
                            targets = [m for m in range(n) if islands[m][0] == other and find(m) != root]
                        if not targets:
                            continue
                        bb = polys.Outline(idx).BBox()
                        x0, y0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
                        x1, y1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
                        y = y0 + radius
                        while y <= y1 - radius and not done:
                            x = x0 + radius
                            while x <= x1 - radius:
                                if (_circle_inside(islands[k], x, y, radius)
                                        and any(_circle_inside(islands[m], x, y, radius) for m in targets)
                                        and _hole_ok(drills, x, y)):
                                    via = pcbnew.PCB_VIA(board)
                                    via.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
                                    via.SetWidth(pcbnew.FromMM(VIA_DIA))
                                    via.SetDrill(pcbnew.FromMM(VIA_DRILL))
                                    via.SetNet(gnd_ni)
                                    board.Add(via)
                                    drills.append((x, y, VIA_DRILL / 2.0))
                                    placed += 1
                                    done = True
                                    break
                                x += 0.1
                            y += 0.1
                        if done:
                            break
                    if done:
                        break
                if done:
                    break
            if not done:
                if _bridge_group_astar(board, islands, members, main_islands, gnd_ni):
                    bridged += 1
                    done = True
                elif _bridge_group_astar(
                    board, islands, members, main_islands, gnd_ni,
                    grid=0.10, track_w=0.15, min_clr=0.205, diag=True, margin_mm=22.0, max_exp=90000,
                ):
                    bridged += 1
                    done = True
            if not done and verbose:
                bb = islands[members[0]][1].Outline(islands[members[0]][2]).BBox()
                print(f"  WARN: could not bridge GND island group near "
                      f"({pcbnew.ToMM(bb.GetLeft()):.1f},{pcbnew.ToMM(bb.GetTop()):.1f})", flush=True)

        if verbose:
            print(f"GND fix pass {pass_idx + 1}: {len(comps)} disconnected group(s), "
                  f"added {placed} stitching via(s) + {bridged} 2-layer GND bridge(s).", flush=True)
        if placed == 0 and bridged == 0:
            return False
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    return False
