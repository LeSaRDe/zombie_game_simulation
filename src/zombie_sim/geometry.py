"""Closed-rectangle collision predicates and deterministic visibility routing."""
from __future__ import annotations
from collections.abc import Mapping
from contextvars import ContextVar
import heapq
import math


def point(value):
    if type(value) is tuple or type(value) is list:
        return float(value[0]), float(value[1])
    if isinstance(value, dict) or isinstance(value, Mapping):
        if "position" in value:
            return point(value["position"])
        return float(value["x"]), float(value["y"])
    return float(value[0]), float(value[1])


def rect(value):
    if type(value) is tuple or type(value) is list:
        return tuple(float(v) for v in value)
    if isinstance(value, dict) or isinstance(value, Mapping):
        if "footprint" in value:
            return rect(value["footprint"])
        return tuple(float(value[k]) for k in ("xmin", "ymin", "xmax", "ymax"))
    return tuple(float(v) for v in value)


def blocking(barrier):
    kind = barrier.get("type", barrier.get("kind", "Obstacle"))
    if kind.lower() == "gate":
        return barrier.get("mode", "CLOSED") == "CLOSED"
    if kind.lower() == "barricade":
        return barrier.get("integrity", 0) > 0
    return barrier.get("blocks_movement", True)


def contains(footprint, p, *, strict=False):
    x0, y0, x1, y1 = rect(footprint); x, y = point(p)
    return x0 < x < x1 and y0 < y < y1 if strict else x0 <= x <= x1 and y0 <= y <= y1


def overlap(a, b, *, strict=False):
    a0,b0,a1,b1 = rect(a); c0,d0,c1,d1 = rect(b)
    return max(a0,c0) < min(a1,c1) and max(b0,d0) < min(b1,d1) if strict else max(a0,c0) <= min(a1,c1) and max(b0,d0) <= min(b1,d1)


def _values(barriers):
    if isinstance(barriers, dict):
        return barriers.values()
    if type(barriers) is tuple or type(barriers) is list:
        return barriers
    return barriers.values() if isinstance(barriers, Mapping) else barriers


def point_blocked(p, barriers):
    return any(blocking(b) and contains(b, p) for b in _values(barriers))


def segment_intersects(a, b, footprint):
    """Liang–Barsky slab intersection including tangent and endpoint contact."""
    return _segment_intersects(point(a), point(b), rect(footprint))


def _segment_intersects(a, b, footprint):
    """The same arithmetic over already-owned numeric coordinates."""
    ax,ay = a; bx,by = b; x0,y0,x1,y1 = footprint
    low, high = 0.0, 1.0
    for start, delta, minimum, maximum in ((ax,bx-ax,x0,x1),(ay,by-ay,y0,y1)):
        if delta == 0:
            if not minimum <= start <= maximum:
                return False
            continue
        entry, leave = sorted(((minimum-start)/delta,(maximum-start)/delta))
        low, high = max(low,entry), min(high,leave)
        if low > high:
            return False
    return True


def segment_clear(a, b, barriers, ignore_id=None):
    return not any(blocking(ob) and (ignore_id is None or str(ob.get("id", ob.get("entity_id"))) != str(ignore_id)) and segment_intersects(a,b,ob) for ob in _values(barriers))


def nearest_point(p, target):
    if isinstance(target, dict) and ("footprint" in target or "xmin" in target):
        x,y = point(p); x0,y0,x1,y1 = rect(target)
        return max(x0,min(x1,x)), max(y0,min(y1,y))
    return point(target)


def distance_to(p, target):
    a,b = point(p), nearest_point(p,target)
    return math.hypot(a[0]-b[0],a[1]-b[1])


class RoutingWorkspace:
    """Owned perceived geometry reused only within a model decision.

    Rectangles and their order are captured at construction. The workspace has
    no world access, and later gate/perception changes require a new workspace.
    Directed visibility memoization preserves the existing floating arithmetic;
    it is bounded even when a caller supplies arbitrarily many different goals.
    """
    def __init__(self, barriers, bounds, *, max_cached_segments=16384):
        dimensions = ((bounds["length"], bounds["width"])
                      if isinstance(bounds, Mapping) else bounds)
        self._initialize(tuple(rect(b) for b in _values(barriers) if blocking(b)),
                         dimensions, max_cached_segments)

    def _initialize(self, rectangles, dimensions, max_cached_segments):
        self.width, self.height = dimensions
        self.rectangles = rectangles
        self._corners = None
        self._visibility = {}
        self._max_cached_segments = max(0, int(max_cached_segments))

    @classmethod
    def _from_normalized(cls, rectangles, dimensions):
        result = object.__new__(cls)
        result._initialize(rectangles, dimensions, 16384)
        return result

    def _legal(self, p):
        x,y = p
        return (0 <= x <= self.width and 0 <= y <= self.height
                and not any(x0 <= x <= x1 and y0 <= y <= y1
                            for x0,y0,x1,y1 in self.rectangles))

    def _clear(self, a, b):
        key = (a,b)
        if key in self._visibility:
            return self._visibility[key]
        result = not any(_segment_intersects(a,b,r) for r in self.rectangles)
        if len(self._visibility) < self._max_cached_segments:
            self._visibility[key] = result
        return result

    def _route_corners(self):
        if self._corners is None:
            eps = max(self.width,self.height,1) * 1e-8
            corners = []
            for x0,y0,x1,y1 in self.rectangles:
                for p in ((x0-eps,y0-eps),(x0-eps,y1+eps),(x1+eps,y0-eps),(x1+eps,y1+eps)):
                    if self._legal(p) and p not in corners:
                        corners.append(p)
            self._corners = tuple(corners)
        return self._corners

    def route(self, start, goal):
        """Exact existing vertex order, tie-breaking and closed collision rules."""
        start,goal = point(start),point(goal)
        if not self._legal(start) or not self._legal(goal):
            return []
        if self._clear(start,goal):
            return [goal]
        vertices = [start,goal]
        # Excluding a coincident start/goal here retains their original indices.
        vertices.extend(p for p in self._route_corners() if p != start and p != goal)
        distances = {0: 0}; previous = {}; queue = [(0,0)]; visited = set()
        while queue:
            length,index = heapq.heappop(queue)
            if index in visited:
                continue
            if index == 1:
                result=[]
                while index:
                    result.append(vertices[index]); index=previous[index]
                return result[::-1]
            visited.add(index)
            for j,p in enumerate(vertices):
                if j in visited or j == index or not self._clear(vertices[index],p):
                    continue
                candidate=length+distance_to(vertices[index],p)
                if candidate < distances.get(j,float("inf")):
                    distances[j]=candidate; previous[j]=index
                    heapq.heappush(queue,(candidate,j))
        return []


_routing_scope = ContextVar('zombie_sim_routing_scope', default=None)


class RoutingScope:
    """Per-model-call routing reuse without changing pinned model artifacts.

    Nested calls create independent scopes. Geometry keys include ordered
    effective rectangles and exact numeric bounds; no world or model capability
    is retained. Exit clears ownership even on model failure/cancellation.
    """
    def __init__(self, *, max_workspaces=8):
        self._limit = max(0, int(max_workspaces))
        self._workspaces = {}
        self._token = None
        self._active = False

    def __enter__(self):
        if self._active:
            raise RuntimeError('Nested model calls require a fresh RoutingScope')
        self._active = True
        self._token = _routing_scope.set(self)
        return self

    def __exit__(self, *exc):
        self._active = False
        self._workspaces.clear()
        _routing_scope.reset(self._token)
        self._token = None

    def route(self, start, goal, barriers, bounds):
        dimensions = ((bounds['length'], bounds['width'])
                      if isinstance(bounds, Mapping) else tuple(bounds))
        rectangles = tuple(rect(b) for b in _values(barriers) if blocking(b))
        # Exact float spelling distinguishes signed zero. Unsupported numeric
        # bound adapters still route normally, but are not used as cache keys.
        key = None
        if (all(type(v) in (int,float) for v in dimensions)
                and all(math.isfinite(v) for r in rectangles for v in r)
                and all(type(v) is int or math.isfinite(v) for v in dimensions)):
            key = (tuple((type(v),v.hex() if type(v) is float else v) for v in dimensions),
                   tuple(tuple(v.hex() for v in r) for r in rectangles))
        workspace = self._workspaces.get(key) if self._active and key is not None else None
        if workspace is None:
            workspace = RoutingWorkspace._from_normalized(rectangles, dimensions)
            if self._active and key is not None and len(self._workspaces) < self._limit:
                self._workspaces[key] = workspace
        return workspace.route(start, goal)


def route(start, goal, barriers, bounds):
    """Shortest visibility polyline, excluding start; [] means no route.

    Clearance selects legal corners, never a collision tolerance. A standalone
    call owns a fresh workspace; the execution owner's model-call scope reuses
    only exactly matching supplied geometry, without modifying model artifacts.
    """
    scope = _routing_scope.get()
    if scope is not None and scope._active:
        return scope.route(start, goal, barriers, bounds)
    return RoutingWorkspace(barriers, bounds).route(start, goal)
