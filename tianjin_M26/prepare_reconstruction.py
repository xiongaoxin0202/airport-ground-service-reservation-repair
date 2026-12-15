"""Prepare observed movements and inferred operating slots on the mapped Tianjin layout."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parent
SOURCE_SCENE = WORKSPACE / 'A 天津机场靠机仿真 - 论文2' / '天津机场动态运行与多机型仿真_20261110'
STAND_SOURCE = SOURCE_SCENE / 'simulation/web/assets/airport/stands_v2.json'
OSM_NODES = SOURCE_SCENE / 'airport_sources/tsn_osm_nodes.json'
OSM_FEATURES = SOURCE_SCENE / 'airport_sources/tsn_osm.json'
SOURCE_SVG = SOURCE_SCENE.parent / '天津机场网络.svg'
M24_DATA = WORKSPACE / '后续工作_20261207_M24_天津六日大容量仿真/data'
DESTINATION = ROOT / 'data'
EARTH_RADIUS_M = 6378137.0
MAX_PROXIMITY_HINT_M = 55.0
STRONG_PROXIMITY_M = 25.0
TERMINAL_OVERRIDE_MARGIN_M = 35.0
MODELED_CLEARANCE_S = 120.0
KEY_WAYS = ('way/44851172', 'way/953711615', 'way/35894292', 'way/93614003', 'way/1343416822')
T1_HISTORY_NODES = ('568596631', '7983085298', '568596633')
WINDOW_STARTS_UTC = ('2025-08-06T16:00:00Z', '2025-10-05T16:00:00Z')

# Same proxy families and bounding dimensions as the M24 stand-service adapter.
FAMILIES = {
    'E195': (39.0, 29.0, 'C909 CRJ9 E190 E195'),
    'A320': (38.0, 36.0, 'A319 A19N A320 A20N'),
    'A321': (45.0, 36.0, 'A321 A21N'),
    'B738': (43.0, 36.0, 'B734 B737 B738 B739 B38M'),
    'A333': (65.0, 61.0, 'A332 A333 B763 B788 B789'),
    'B773': (75.0, 65.0, 'A359 B77L B77W'),
}
AIRFRAME = {code: family for family, (_, _, codes) in FAMILIES.items() for code in codes.split()}
WIDE_FAMILIES = {'A333', 'B773'}


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as source:
        return list(csv.DictReader(source))


def write_csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as destination:
        writer = csv.DictWriter(destination, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_stands():
    layout = load(STAND_SOURCE)
    source_nodes = {row['id']: row for row in load(OSM_NODES)['elements'] if row['type'] == 'node'}
    source_ways = {f"way/{row['id']}": row for row in load(OSM_FEATURES)['elements'] if row['type'] == 'way'}
    stands = {}
    archived_guidance = {}
    for stand in sorted(layout['stands'], key=lambda row: int(row['id'])):
        if not stand['enabled']:
            continue
        label = stand['id']
        ref = source_nodes[int(stand['gate_source_id'].partition('/')[2])]
        compatible = [name for name, (length, span, _) in FAMILIES.items()
                      if length <= stand['max_length_m'] and span <= stand['max_wingspan_m']]
        guidance = {source_id: source_ways[source_id]['timestamp'] for source_id in stand['guidance_source_ids']}
        archived_guidance.update(guidance)
        stands[label] = {
            'model_stand_id': label, 'stand_ref': label, 'enabled': True,
            'stand_kind': stand['kind'], 'terminal_area': stand['terminal'], 'stand_size': stand['geometric_class'],
            'public_position_lat': ref['lat'], 'public_position_lon': ref['lon'],
            'position_east_m': stand['position_enu_m'][0], 'position_north_m': stand['position_enu_m'][1],
            'nose_stop_east_m': stand['nose_stop_enu_m'][0], 'nose_stop_north_m': stand['nose_stop_enu_m'][1],
            'inferred_heading_deg': stand['heading_deg'], 'pose_status': stand['pose_status'],
            'max_wingspan_m': stand['max_wingspan_m'], 'max_length_m': stand['max_length_m'],
            'unconditional_conflict_stands': '|'.join(stand['a320_conflict_stands']),
            'wide_conflict_stands': '|'.join(stand['large_aircraft_blocks']),
            'compatible_aircraft_families': '|'.join(compatible), 'public_source_id': stand['gate_source_id'],
            'public_node_last_observed_edit': ref.get('timestamp', ''), 'public_node_source_version': ref.get('version', ''),
            'guidance_last_observed_edit': max(guidance.values()),
            'geometry_source': stand['geometry_source'], 'capacity_source': stand['capacity_source'],
        }
    require(len(stands) == 57, 'Expected all 57 enabled Tianjin reference stands')
    require(stands['115']['unconditional_conflict_stands'] == '116' and
            '115' in stands['116']['unconditional_conflict_stands'].split('|'), 'Missing 115/116 exclusion')
    evidence = {
        'stand_label_nodes': {'count': len(stands),
                              'edits_by_year': dict(Counter(v['public_node_last_observed_edit'][:4] for v in stands.values())),
                              'latest_recorded_edit': max(v['public_node_last_observed_edit'] for v in stands.values())},
        'stand_guidance_ways': {'count': len(archived_guidance),
                              'edits_by_year': dict(Counter(t[:4] for t in archived_guidance.values())),
                              'latest_recorded_edit': max(archived_guidance.values())},
        'other_key_layout_ways': {source_id: source_ways[source_id]['timestamp'] for source_id in KEY_WAYS},
        'scope': 'Last edits of frozen public map objects are historical evidence for the referenced stand labels and guidance. Individual member nodes, broader features, traffic permissions and stand availability are not comprehensively dated.'
    }
    return layout, stands, evidence


def svg_coordinates():
    """Invert the frozen Matplotlib figure’s displayed coordinate ticks."""
    svg = SOURCE_SVG.read_text(encoding='utf-8')
    for anchor in ('69.944521', '262.333849', '889.582729', '697.193401', '+1.306e7', '4.738'):
        require(anchor in svg, f'SVG coordinate anchor changed: {anchor}')
    coordinates = {}
    for label, x, y in re.findall(r'<!-- (S\d+) -->\s*<g transform="translate\(([-\d.]+) ([-\d.]+)\)', svg):
        east = 13061000 + (float(x) - 69.944521) * 1000 / 192.389328
        north = 4738000 + (889.582729 - float(y)) * 1000 / 192.389328
        lat = math.degrees(2 * math.atan(math.exp(north / EARTH_RADIUS_M)) - math.pi / 2)
        lon = math.degrees(east / EARTH_RADIUS_M)
        coordinates[label] = (lat, lon)
    return coordinates


def t1_history_evidence():
    history = [(f'https://api.openstreetmap.org/api/0.6/way/953711615/history', DESTINATION / 'osm_t1_way_history.xml', 'way')]
    for ref in T1_HISTORY_NODES:
        history.append((f'https://api.openstreetmap.org/api/0.6/node/{ref}/history', DESTINATION / f'osm_t1_node_{ref}_history.xml', 'node'))
    if any(not path.exists() for _, path, _ in history):
        return None

    versions = []
    for url, path, kind in history:
        xml = ElementTree.parse(path).getroot()
        sequence = sorted(xml.findall(kind), key=lambda elem: elem.get('timestamp'))
        demand_versions = [max((elem for elem in sequence if elem.get('timestamp') <= date),
                               key=lambda elem: elem.get('timestamp')) for date in WINDOW_STARTS_UTC]
        require(demand_versions[0].get('version') == demand_versions[1].get('version'), f'Intermediate object edit in {path.name}')
        versions.append((url, path, demand_versions[0], sequence[-1]))
    old_way, frozen_way = versions[0][2:]
    old_ids = [item.get('ref') for item in old_way.findall('nd')]
    frozen_ids = [item.get('ref') for item in frozen_way.findall('nd')]
    require([ref for ref in old_ids if ref != T1_HISTORY_NODES[1]] == frozen_ids, 'T1 history changed unexpectedly')

    node_evidence = []
    for _, _, historical, latest in versions[1:]:
        node_evidence.append({'node_id': historical.get('id'), 'historical': historical.attrib,
                              'later': latest.attrib})
    a, b, c = [(float(row['historical']['lat']), float(row['historical']['lon'])) for row in node_evidence]
    b_xy = ((b[1] - a[1]) * 111195 * math.cos(math.radians(a[0])), (b[0] - a[0]) * 111195)
    c_xy = ((c[1] - a[1]) * 111195 * math.cos(math.radians(a[0])), (c[0] - a[0]) * 111195)
    local_cross_product = abs(c_xy[0] * b_xy[1] - c_xy[1] * b_xy[0])
    for row in node_evidence:
        for epoch in ('historical', 'later'):
            row[epoch] = {key: row[epoch][key] for key in ('version', 'timestamp', 'lat', 'lon')}
    return {
        'historical_way_version': old_way.get('version'), 'historical_way_timestamp': old_way.get('timestamp'),
        'latest_way_version': frozen_way.get('version'), 'latest_way_timestamp': frozen_way.get('timestamp'),
        'historical_way_member_count': len(old_ids), 'latest_way_member_count': len(frozen_ids),
        'removed_member_id': T1_HISTORY_NODES[1], 'nodes': node_evidence,
        'removed_vertex_distance_to_earlier_chord_m': round(local_cross_product / math.hypot(*c_xy), 3),
        'sources': [{'url': url, 'archived_file': path.name, 'sha256': sha256(path)} for url, path, _, _ in versions],
        'scope': 'Both operational windows use version 3. The frozen map used version 4 with one omitted way member and a revised adjacent member coordinate. This local history check does not alter stand poses or reconstruct all historical building boundaries.'
    }


def proxy_distance(point, stand):
    lat, lon = point
    return 111195 * math.hypot(lat - stand['public_position_lat'],
                              math.cos(math.radians(lat)) * (lon - stand['public_position_lon']))


def add_carrier(row):
    for field in ('source_flight_number', 'flight_id'):
        label = row[field].strip().upper()
        if re.fullmatch(r'F[0-9]+', label):
            continue
        designator = re.fullmatch(r'([A-Z][A-Z0-9]|[0-9][A-Z])[0-9]{1,4}[A-Z]?', label)
        if designator:
            return {**row, 'carrier_code': designator[1], 'carrier_source': 'source_marketing_designator:' + field}
    return {**row, 'carrier_code': '', 'carrier_source': 'unknown_in_source'}


def load_terminal_rules(path):
    if not path.exists():
        return {'carrier_preferences': {}, 'source': '', 'scope': 'No documented carrier rule was supplied.'}
    rules = load(path)
    require(bool(rules['source']) and bool(rules['scope']), 'Document the source and scope of terminal preferences')
    require(all(value in {'T1', 'T2'} for value in rules['carrier_preferences'].values()), 'Invalid terminal preference')
    return rules


def get_turn_carrier(turn, movements):
    sides = [movements[key] for key in (turn['arrival_movement_id'], turn['departure_movement_id']) if key]
    codes = [row['carrier_code'] for row in sides if row['carrier_code']]
    if len(set(codes)) > 1:
        return '', 'ambiguous_distinct_source_marketing_designators'
    if not codes:
        return '', 'unknown_in_source'
    basis = 'two_matching_source_marketing_designators' if len(codes) == 2 else 'one_source_marketing_designator'
    return codes[0], basis


def assign_turns(turns, movements, stands, proximity, rules):
    result = []
    by_block = defaultdict(list)
    for turn in turns:
        by_block[turn['block_id']].append(turn)
    fixed_conflicts = {k: set(v['unconditional_conflict_stands'].split('|')) - {''} for k, v in stands.items()}
    wide_conflicts = {k: set(v['wide_conflict_stands'].split('|')) - {''} for k, v in stands.items()}
    for block, planned in by_block.items():
        stand_free = defaultdict(float)
        blocked_by_wide = defaultdict(float)
        assignments = Counter()
        for turn in sorted(planned, key=lambda row: (float(row['work_release_s']), row['turn_id'])):
            family = AIRFRAME[turn['aircraft_code']]
            wide = family in WIDE_FAMILIES
            release = float(turn['work_release_s'])
            duration = max(0., float(turn['proxy_due_s']) - release)
            carrier, carrier_source = get_turn_carrier(turn, movements)
            pref = rules['carrier_preferences'].get(carrier, '')
            distances = proximity.get(turn['source_stand_node'], {})
            plausible_hint = bool(distances) and min(distances.values()) <= MAX_PROXIMITY_HINT_M
            candidates = []
            for stand_id, record in stands.items():
                if family not in record['compatible_aircraft_families'].split('|'):
                    continue
                conflicting = {stand_id} | fixed_conflicts[stand_id]
                if wide:
                    conflicting |= wide_conflicts[stand_id]
                start = max(release, blocked_by_wide[stand_id], *(stand_free[label] for label in conflicting))
                candidates.append((stand_id, start))
            require(candidates, f'No dimensionally compatible stand for {family}')
            start = min(wait for _, wait in candidates)
            available = [label for label, wait in candidates if wait == start]
            override = set()
            if plausible_hint and pref:
                preferred_distance = min((distances[label] for label in available if stands[label]['terminal_area'] == pref),
                                         default=0.)
                override = {label for label in available if stands[label]['terminal_area'] != pref
                            and distances[label] <= STRONG_PROXIMITY_M
                            and preferred_distance - distances[label] >= TERMINAL_OVERRIDE_MARGIN_M}

            def rank(label):
                record = stands[label]
                return (bool(pref and record['terminal_area'] != pref and label not in override),
                        bool(not wide and record['stand_size'] == 'E'), distances[label] if plausible_hint else 0.,
                        assignments[label], int(label))

            selected = min(available, key=rank)
            end = start + duration + MODELED_CLEARANCE_S
            stand = stands[selected]
            stand_free[selected] = end
            if wide:
                for neighbor in wide_conflicts[selected]:
                    blocked_by_wide[neighbor] = max(blocked_by_wide[neighbor], end)
            assignments[selected] += 1
            result.append({
                **turn, 'model_stand_id': selected, 'stand_ref': selected,
                'stand_kind': stand['stand_kind'], 'stand_size': stand['stand_size'], 'terminal_area': stand['terminal_area'],
                'model_aircraft_family': family, 'carrier_code': carrier, 'carrier_source': carrier_source,
                'preferred_terminal': pref, 'terminal_preference_satisfied': int(stand['terminal_area'] == pref) if pref else '',
                'terminal_preference_overridden_by_svg': int(selected in override) if pref else '',
                'stand_assignment_basis': 'compatible_nominal_occupancy_with_svg_hint' if plausible_hint else 'compatible_nominal_occupancy_and_balance',
                'svg_hint_nearest_public_stand': min(distances, key=lambda label: (distances[label], int(label))) if distances else '',
                'svg_hint_selected_stand_distance_m': round(distances[selected], 3) if plausible_hint else '',
                'stand_nominal_start_s': start, 'stand_nominal_end_s': end,
                'stand_nominal_wait_s': start - release,
            })
    return result


def check_allocations(turns, stands):
    by_block = defaultdict(list)
    for row in turns:
        by_block[row['block_id']].append(row)
    for block, rows in by_block.items():
        active = []
        for new in sorted(rows, key=lambda row: (row['stand_nominal_start_s'], row['turn_id'])):
            selected = new['model_stand_id']
            profile = stands[selected]
            require(new['model_aircraft_family'] in profile['compatible_aircraft_families'].split('|'), 'Size violation')
            active = [old for old in active if old['stand_nominal_end_s'] > new['stand_nominal_start_s']]
            for old in active:
                neighbor = old['model_stand_id']
                mutual = neighbor in profile['unconditional_conflict_stands'].split('|')
                blocks_old = new['model_aircraft_family'] in WIDE_FAMILIES and neighbor in profile['wide_conflict_stands'].split('|')
                blocks_new = old['model_aircraft_family'] in WIDE_FAMILIES and selected in stands[neighbor]['wide_conflict_stands'].split('|')
                require(not (selected == neighbor or mutual or blocks_old or blocks_new),
                        f'Overlapping nominal allocations {block}: {new["turn_id"]} and {old["turn_id"]}')
            active.append(new)


def carrier_rule_table(moves, turns, rules):
    directory = ROOT / 'public_sources/airport_airlines.txt'
    names = {}
    if directory.is_file():
        lines = directory.read_text(encoding='utf-8-sig').splitlines()
        if '简称' in lines:
            for previous, line in zip(lines[lines.index('简称'):], lines[lines.index('简称') + 1:]):
                if line.startswith('问询服务热线'):
                    break
                if re.fullmatch(r'[A-Z0-9]{2}', line):
                    names[line] = previous
    names['FU'] = '福州航空'
    movements = Counter(row['carrier_code'] for row in moves)
    labeled_turns = Counter(row['carrier_code'] for row in turns)
    preference_met = Counter(row['carrier_code'] for row in turns if row['terminal_preference_satisfied'] == 1)
    overrides = Counter(row['carrier_code'] for row in turns if row['terminal_preference_overridden_by_svg'] == 1)
    return [dict(
        营销航司代码=code or '未知或未判定', 公开名称=names.get(code, ''), 源航段数=movements[code],
        关联的模型周转数=labeled_turns[code], 软航站楼偏好=rules['carrier_preferences'].get(code, '无'),
        偏好满足周转数=preference_met[code], 源图近邻优先例外数=overrides[code],
        机位分配规则='先满足机型尺寸、相邻互斥和机位可用时间，再按软偏好、源图距离及固定顺序分配。',
    ) for code in sorted(set(movements) | set(labeled_turns), key=lambda code: (not code, code))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=DESTINATION)
    parser.add_argument('--terminal-rules', type=Path, default=ROOT / 'terminal_rules.json')
    args = parser.parse_args()
    inherited = load(M24_DATA / 'demand_audit.json')
    for name, expected in inherited['outputs'].items():
        require(sha256(M24_DATA / name) == expected, f'Demand input changed: {name}')
    moves = [add_carrier(row) for row in read_csv(M24_DATA / 'movements.csv')]
    movements = {row['movement_id']: row for row in moves}
    source_turns = read_csv(M24_DATA / 'turns.csv')
    expected_movements = Counter(mid for turn in source_turns for mid in
                                 (turn['arrival_movement_id'], turn['departure_movement_id']) if mid)
    require(len(movements) == len(moves) == 2539 and expected_movements == Counter(movements.keys())
            and len(source_turns) == 1551, 'Missing or repeated demand records')
    layout, stands, historical_evidence = load_stands()
    historical_evidence['T1_boundary_version_check'] = t1_history_evidence()
    coordinates = svg_coordinates()
    source_nodes = sorted({move['source_stand_node'] for move in moves})
    proximity = {node: {label: proxy_distance(coordinates[node], stand) for label, stand in stands.items()}
                 for node in source_nodes if node in coordinates}
    rules = load_terminal_rules(args.terminal_rules)
    turns = assign_turns(source_turns, movements, stands, proximity, rules)
    check_allocations(turns, stands)

    hint_rows = []
    for node in source_nodes:
        distances = proximity.get(node, {})
        closest = min(distances, key=lambda label: (distances[label], int(label))) if distances else ''
        hint_rows.append({'source_stand_node': node, 'svg_label_found': int(node in coordinates),
                          'nearest_public_stand_hint': closest, 'nearest_distance_m': round(distances[closest], 3) if closest else '',
                          'hint_used_at_threshold': int(bool(closest) and distances[closest] <= MAX_PROXIMITY_HINT_M),
                          'assignment_evidence': 'approximate_plot_proximity_only'})

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / 'movements.csv', moves)
    write_csv(out / 'turns.csv', turns)
    write_csv(out / 'historical_stands.csv', list(stands.values()))
    write_csv(out / 'stand_svg_hints.csv', hint_rows)
    write_csv(out / '航司机位分配规则.csv', carrier_rule_table(moves, turns, rules))
    blocks = {}
    for block in inherited['by_block']:
        block_turns = [turn for turn in turns if turn['block_id'] == block]
        blocks[block] = {'modeled_turns': len(block_turns), 'assigned_public_stands': len({t['model_stand_id'] for t in block_turns}),
                         'modeled_turns_with_nominal_wait': sum(t['stand_nominal_wait_s'] > 0 for t in block_turns),
                         'max_modeled_nominal_wait_s': max(t['stand_nominal_wait_s'] for t in block_turns),
                         'assignments_by_stand': dict(sorted(Counter(t['model_stand_id'] for t in block_turns).items())),
                         'assignments_by_terminal_area': dict(Counter(t['terminal_area'] for t in block_turns)),
                         'assignments_by_evidence': dict(Counter(t['stand_assignment_basis'] for t in block_turns))}
    assets = [M24_DATA / 'demand_audit.json', M24_DATA / 'movements.csv', M24_DATA / 'turns.csv', STAND_SOURCE, OSM_NODES, OSM_FEATURES, SOURCE_SVG]
    if args.terminal_rules.exists():
        assets.append(args.terminal_rules.resolve())
    carrier_directory = ROOT / 'public_sources/airport_airlines.txt'
    if carrier_directory.exists():
        assets.append(carrier_directory)
    audit = {
        'schema_version': 1,
        'scope': 'Reconstructed historical operations using observed flight-movement demand and mapped public Tianjin stand infrastructure. Each individual stand assignment and rotation is modeled.',
        'sources': {str(path.relative_to(WORKSPACE) if path.is_relative_to(WORKSPACE) else path): sha256(path) for path in assets},
        'source_frozen_osm_snapshot': '2026-11-10',
        'historical_map_evidence': historical_evidence,
        'layout_pose_status': {'historically_surveyed': layout['stop_pose_surveyed'], 'capacity_certified': layout['capacity_certified']},
        'operational_permissions_observed': False,
        'movements': len(moves), 'modeled_turns': len(turns),
        'retained_source_direction_endpoint_mismatches': sum(int(move['direction_endpoint_mismatch']) for move in moves),
        'same_day_duplicate_source_ids': {d: v['same_day_reused_source_flight_ids'] for d, v in inherited['by_day'].items()},
        'enabled_stands': len(stands), 'mapped_inventory_by_kind': dict(Counter(stand['stand_kind'] for stand in stands.values())),
        'modeled_widebody_compatible_stands': [k for k, v in stands.items() if v['stand_size'] == 'E'],
        'excluded_source_stands': {stand['id']: stand['disabled_reasons'] for stand in layout['stands'] if not stand['enabled']},
        'carrier_marketing_designator_rows': sum(bool(move['carrier_code']) for move in moves),
        'carrier_unknown_rows': sum(not move['carrier_code'] for move in moves),
        'carrier_rule': 'Demand Fxxx labels are internal identifiers. Retain a marketing designator from source flight numbers when present. A marketing designator does not establish the physical operator or rotation. Conflicting designators on both sides of an inherited proxy turn are left unresolved at turn level.',
        'turn_carrier_source_counts': dict(Counter(turn['carrier_source'] for turn in turns)),
        'terminal_rules': rules, 'turns_with_terminal_preference': sum(bool(turn['preferred_terminal']) for turn in turns),
        'terminal_preference_satisfied_turns': sum(turn['terminal_preference_satisfied'] == 1 for turn in turns),
        'terminal_preference_overridden_by_svg': sum(turn['terminal_preference_overridden_by_svg'] == 1 for turn in turns),
        'rotations': inherited['rotation_policy'],
        'nominal_stand_assignment': {
            'compatibility': 'Match the source aircraft code to a research envelope and compare length and wingspan to the stand inventory limits.',
            'fixed_exclusions': 'Honor the stand inventory mutual exclusions including 115/116. Honor directed large-aircraft blocking whenever its stand receives a wide-body proxy.',
            'priority': ['earliest nominal occupancy after compatibility and exclusions', 'documented soft carrier terminal preference',
                         'preserve E-size slots for wider aircraft when tied', 'usable source SVG proximity',
                         'fewest assignments in the block', 'numeric stand label'],
            'occupancy_duration_s': 'Modeled target minus work release plus modeled_clearance_s, shifted if a stand is not nominally free.',
            'modeled_clearance_s': MODELED_CLEARANCE_S,
            'terminal_override': {'eligible_hint_distance_m': STRONG_PROXIMITY_M, 'minimum_advantage_m': TERMINAL_OVERRIDE_MARGIN_M,
                                  'scope': 'An available nonpreferred stand at most 25 m from the approximate source point can tie the terminal preference when it beats every equally available preferred-terminal stand by at least 35 m.'},
            'scope': 'Nominal allocation chooses a fixed stand. Runtime may wait for actual simulated availability and enforces physical exclusion independently. No source timestamp was moved.'},
        'svg_hint': {'method': 'Invert frozen Matplotlib coordinate ticks provisionally as EPSG:3857 and measure to frozen public labelled points. Text placement and missing CRS limit accuracy. The S suffix is never interpreted as an official stand label.',
                     'acceptance_distance_m': MAX_PROXIMITY_HINT_M, 'source_stand_labels': len(source_nodes),
                     'labels_with_hint': sum(row['hint_used_at_threshold'] for row in hint_rows)},
        'by_day_observed': inherited['by_day'], 'by_block': blocks,
        'verified': ['every source movement linked once', 'each proxy turn has a compatible stand',
                     'no overlapping nominal stand intervals or screened-neighbor conflicts', 'all source time and movement keys retained'],
        'outputs': {name: sha256(out / name) for name in ('movements.csv', 'turns.csv', 'historical_stands.csv',
                                                         'stand_svg_hints.csv', '航司机位分配规则.csv')},
    }
    (out / 'reconstruction_audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Reconstructed {len(turns)} turns from {len(moves)} movements across {len(stands)} enabled mapped stands.')


if __name__ == '__main__':
    main()
