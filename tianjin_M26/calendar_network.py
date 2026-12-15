"""Deterministic OSM-based abstract service routes for the 57-stand case."""

from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import heapq
import json
import math


INPUTS = Path(__file__).resolve().parent / 'model_inputs'


def load(name):
    return json.loads((INPUTS / name).read_text(encoding='utf-8'))


def shortest_tree(graph, start):
    distance = {start: 0.}
    parent = {}
    queue = [(0., start)]
    while queue:
        value, node = heapq.heappop(queue)
        if distance[node] != value:
            continue
        for adjacent, (length, edge) in sorted(graph[node].items()):
            total = value + length
            if total < distance.get(adjacent, math.inf):
                distance[adjacent] = total
                parent[adjacent] = (node, edge, length)
                heapq.heappush(queue, (total, adjacent))
    return distance, parent


def components(graph):
    unseen = set(graph)
    while unseen:
        start = min(unseen)
        distance, _ = shortest_tree(graph, start)
        unseen.difference_update(distance)
        if len(distance) >= 5:
            yield sorted(distance)


def feature_graph(raw):
    graph = defaultdict(dict)
    for feature in raw['features']:
        tags = feature['properties'].get('tags', {})
        if tags.get('highway') != 'service' or tags.get('service') == 'parking_aisle':
            continue
        if feature['geometry']['type'] != 'LineString':
            continue
        points = [tuple(round(coordinate, 1) for coordinate in xy[:2])
                  for xy in feature['geometry']['coordinates']]
        for a, b in zip(points, points[1:]):
            length = math.dist(a, b)
            if length <= 1.:
                continue
            first, second = sorted((a, b))
            edge = 'road:' + '/'.join(f'{x:.1f},{y:.1f}' for x, y in (first, second))
            graph[a][b] = graph[b][a] = (length, edge)
    return graph


def component_connections(nodes, stands):
    connections = []
    for stand in stands:
        point = stand['position_enu_m']
        nearest = min(nodes, key=lambda node: (math.dist(node, point), node))
        connections.append((nearest, math.dist(nearest, point)))
    return connections


@lru_cache(maxsize=1)
def build_network():
    service = load('service_spec.json')
    for name, expected in service['frozen_layout_sha256'].items():
        if sha256((INPUTS / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Airport model input hash mismatch for {name}')
    stands = {str(s['id']): s for s in load('stands_v2.json')['stands'] if s['enabled']}
    areas = defaultdict(list)
    for stand in stands.values():
        areas[stand['terminal']].append(stand)
    graph = feature_graph(load('tsn_metric.geojson'))
    connected = list(components(graph))
    routes, depots = {}, {}
    edges = {}
    for area, local in sorted(areas.items()):
        candidates = [(sum(distance for _, distance in joins), nodes[0], nodes, joins)
                      for nodes in connected for joins in [component_connections(nodes, local)]]
        _, _, nodes, joins = min(candidates, key=lambda item: item[:2])
        center = tuple(sum(s['position_enu_m'][i] for s in local) / len(local) for i in range(2))
        # Medoid of the connection points by Euclidean distance to the area
        # center. Depots are analysis nodes, not observed GSE parking locations.
        depot = min({node for node, _ in joins}, key=lambda node: (math.dist(node, center), node))
        depots[area] = {'enu_m': depot, 'mapped_service_component_nodes': len(nodes),
                        'stands': len(local)}
        _, parent = shortest_tree(graph, depot)
        for stand, (node, connector_length) in zip(local, joins):
            stand_id = str(stand['id'])
            segments = []
            entry = node
            while node != depot:
                previous, edge, length = parent[node]
                segments.append((edge, length))
                edges[edge] = {'length_m': length, 'kind': 'mapped_service_way'}
                node = previous
            segments.reverse()
            access = 'stand_access:' + stand_id
            segments.append((access, connector_length))
            edges[access] = {'length_m': connector_length, 'kind': 'inferred_stand_spur'}
            routes[stand_id] = {'area': area, 'entry_enu_m': entry, 'segments': segments,
                                'distance_m': sum(length for _, length in segments)}
    return {'stands': stands, 'depots': depots, 'edges': edges, 'routes': routes,
            'inputs_sha256': service['frozen_layout_sha256'],
            'scope': 'OSM service-way abstraction with inferred point connections and virtual depots'}
