"""Synthetic apron geometry and deterministic shortest paths.

All coordinates and traffic rules are engineering assumptions, not an airport map.
Road vehicles wait in off-network parking/staging bays; they never queue on a lane.
"""
from __future__ import annotations

from dataclasses import dataclass
import heapq
import math


@dataclass
class RoadNetwork:
    nodes: dict
    edges: dict
    adjacency: dict
    stand_nodes: dict
    depot_node: str = "depot"

    def shortest_path(self, source, target):
        if source == target:
            return [source], 0.0
        heap = [(0.0, (source,), source)]
        best = {source: (0.0, (source,))}
        while heap:
            dist, path, node = heapq.heappop(heap)
            if best.get(node) != (dist, path):
                continue
            if node == target:
                return list(path), dist
            for other in sorted(self.adjacency[node]):
                edge = self.edges[edge_id(node, other)]
                proposal = (dist + edge["length_m"], path + (other,))
                if other not in best or proposal < best[other]:
                    best[other] = proposal
                    heapq.heappush(heap, (*proposal, other))
        raise ValueError(f"Disconnected road nodes {source!r}, {target!r}")

    def as_dict(self):
        return dict(nodes=self.nodes, edges=self.edges, stand_nodes=self.stand_nodes,
                    depot_node=self.depot_node)


def edge_id(a, b):
    return "edge:" + "|".join(sorted((a, b)))


def build_network(n_stands, layout="linear", stand_spacing_m=65.0):
    if layout not in ("linear", "split", "loop"):
        raise ValueError("layout must be linear, split or loop")
    if not math.isfinite(stand_spacing_m) or stand_spacing_m < 40:
        raise ValueError("stand_spacing_m must be finite and >=40")
    cols = math.ceil(n_stands / 2)
    nodes = {"depot": {"x": -100.0, "y": 0.0}}
    edges, adj, stands = {}, {"depot": []}, {}

    def node(name, x, y):
        nodes[name] = dict(x=float(x), y=float(y))
        adj[name] = []

    def link(a, b):
        length = math.hypot(nodes[a]["x"] - nodes[b]["x"], nodes[a]["y"] - nodes[b]["y"])
        edges[edge_id(a, b)] = dict(a=a, b=b, length_m=length, capacity=1)
        adj[a].append(b)
        adj[b].append(a)

    for row, sign in enumerate((-1, 1)):
        for col in range(cols):
            road = f"r{row}_{col:02d}"
            node(road, col * stand_spacing_m, sign * 55.0)
            if col:
                link(f"r{row}_{col-1:02d}", road)
            index = row * cols + col
            if index < n_stands:
                stand = f"ST{index:03d}"
                snode = f"bay_{stand}"
                node(snode, col * stand_spacing_m, sign * 115.0)
                link(road, snode)
                stands[stand] = snode
        link("depot", f"r{row}_00")
    crossings = (range(0, cols, 4) if layout == "linear" else
                 sorted(set((0, cols//2, cols-1))) if layout == "split" else
                 sorted(set((0, cols-1))))
    for col in crossings:
        link(f"r0_{col:02d}", f"r1_{col:02d}")
    return RoadNetwork(nodes, edges, adj, stands)


def straight_path(network, source, target):
    a, b = network.nodes[source], network.nodes[target]
    return [source, target], math.hypot(a["x"]-b["x"], a["y"]-b["y"])
