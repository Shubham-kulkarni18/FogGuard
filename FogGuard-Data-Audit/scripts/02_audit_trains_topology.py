"""Step 2 (Tasks B & D): Audit train, station, and RSTGCN topology datasets."""

from __future__ import annotations

import json
from collections import Counter

import pandas as pd

from common import (
    DATA_CACHE,
    clean_station_code,
    clean_train_number,
    haversine_km,
    save_json,
)


def is_in_up_bihar_bbox(lat: float | None, lon: float | None) -> bool:
    """Approximate bounding box covering Uttar Pradesh and Bihar."""
    if lat is None or lon is None:
        return False
    return 24.0 <= lat <= 30.5 and 77.2 <= lon <= 88.2


def extract_commercial_halts(route: list[dict]) -> list[dict]:
    """Filter Indian-Railway-Data completeOrderedRoute to likely commercial halts."""
    if not route:
        return []
    halts = []
    n = len(route)
    for idx, stop in enumerate(route):
        arr = stop.get("arrivalTime")
        dep = stop.get("departureTime")
        # Keep origin, destination, or stops with distinct arrival and departure times
        if idx == 0 or idx == n - 1 or (arr and dep and arr != dep):
            halts.append(stop)
    return halts


def audit_stations(stations_raw: list[dict], zones_map: dict[str, str]) -> tuple[dict, dict[str, dict]]:
    """Validate station metadata, coordinates, and zone alignment against RSTGCN."""
    seen_codes: Counter[str] = Counter()
    station_lookup: dict[str, dict] = {}
    missing_coords = []
    out_of_india_bounds = []
    zero_zero_coords = []
    state_counts: Counter[str] = Counter()

    for rec in stations_raw:
        code = clean_station_code(rec.get("code"))
        seen_codes[code] += 1
        coords = rec.get("coordinates") or {}
        lat = coords.get("latitude")
        lon = coords.get("longitude")
        state = (rec.get("state") or "").strip()
        state_counts[state or "<EMPTY>"] += 1

        lat_f, lon_f = None, None
        if lat is None or lon is None:
            missing_coords.append(code)
        else:
            try:
                lat_f = float(lat)
                lon_f = float(lon)
                if lat_f == 0.0 and lon_f == 0.0:
                    zero_zero_coords.append(code)
                if not (6.0 <= lat_f <= 38.0 and 68.0 <= lon_f <= 98.0):
                    out_of_india_bounds.append({"code": code, "lat": lat_f, "lon": lon_f, "state": state})
            except (TypeError, ValueError):
                missing_coords.append(code)
                lat_f, lon_f = None, None

        if code and code not in station_lookup:
            station_lookup[code] = {
                "code": code,
                "name": (rec.get("name") or "").strip(),
                "state": state,
                "zone": (rec.get("zone") or "").strip(),
                "lat": lat_f,
                "lon": lon_f,
            }

    dup_codes = {k: v for k, v in seen_codes.items() if v > 1}
    rstgcn_codes = {clean_station_code(k) for k in zones_map}
    in_rstgcn_not_ird = sorted(rstgcn_codes - set(station_lookup.keys()))

    zone_matches = 0
    zone_ird_empty = 0
    zone_case_only_diff = 0
    zone_true_mismatches = []
    for st_code in rstgcn_codes & set(station_lookup.keys()):
        z_ird = station_lookup[st_code]["zone"]
        z_rst = str(zones_map[st_code]).strip()
        if not z_ird:
            zone_ird_empty += 1
        elif z_ird == z_rst:
            zone_matches += 1
        elif z_ird.upper() == z_rst.upper():
            zone_case_only_diff += 1
        else:
            zone_true_mismatches.append({"code": st_code, "ird_zone": z_ird, "rstgcn_zone": z_rst})

    up_bihar_bbox_count = sum(
        1 for s in station_lookup.values() if is_in_up_bihar_bbox(s["lat"], s["lon"])
    )

    summary = {
        "ird_station_records": len(stations_raw),
        "ird_unique_codes": len(station_lookup),
        "ird_duplicate_codes_count": len(dup_codes),
        "ird_empty_state_count": state_counts.get("<EMPTY>", 0),
        "ird_uttar_pradesh_labeled": state_counts.get("Uttar Pradesh", 0),
        "ird_bihar_labeled": state_counts.get("Bihar", 0),
        "ird_delhi_nct_labeled": state_counts.get("Delhi NCT", 0),
        "ird_up_bihar_bbox_stations": up_bihar_bbox_count,
        "ird_missing_coords_count": len(missing_coords),
        "ird_zero_zero_coords_count": len(zero_zero_coords),
        "ird_out_of_india_bounds_count": len(out_of_india_bounds),
        "ird_out_of_india_bounds_sample": out_of_india_bounds[:10],
        "rstgcn_stations_count": len(rstgcn_codes),
        "rstgcn_in_ird_count": len(rstgcn_codes & set(station_lookup.keys())),
        "rstgcn_missing_from_ird_count": len(in_rstgcn_not_ird),
        "rstgcn_missing_from_ird_sample": in_rstgcn_not_ird[:20],
        "zone_exact_matches": zone_matches,
        "zone_ird_empty_count": zone_ird_empty,
        "zone_case_only_diff_count": zone_case_only_diff,
        "zone_true_mismatches_count": len(zone_true_mismatches),
        "zone_true_mismatches_sample": zone_true_mismatches[:15],
    }
    return summary, station_lookup


def audit_edges(
    edges_df: pd.DataFrame, station_lookup: dict[str, dict]
) -> tuple[dict, set[tuple[str, str]], set[tuple[str, str]]]:
    """Validate RSTGCN IRN_edges.csv directionality and distances vs Haversine."""
    edges_df = edges_df.copy()
    edges_df["from_clean"] = edges_df["from"].map(clean_station_code)
    edges_df["to_clean"] = edges_df["to"].map(clean_station_code)
    directed_set = set(zip(edges_df["from_clean"], edges_df["to_clean"]))
    undirected_set = directed_set | {(b, a) for a, b in directed_set}
    reverse_present = sum(1 for a, b in directed_set if (b, a) in directed_set)

    missing_endpoints = 0
    zero_zero_endpoints = 0
    geodesic_gt_track = []
    extreme_ratios = []
    zero_or_neg_dist = int((edges_df["distance"] <= 0).sum())

    for row in edges_df.itertuples(index=False):
        s_from = station_lookup.get(row.from_clean)
        s_to = station_lookup.get(row.to_clean)
        if not s_from or not s_to or s_from["lat"] is None or s_to["lat"] is None:
            missing_endpoints += 1
            continue
        if (s_from["lat"] == 0.0 and s_from["lon"] == 0.0) or (s_to["lat"] == 0.0 and s_to["lon"] == 0.0):
            zero_zero_endpoints += 1
            continue
        geo_km = haversine_km(s_from["lat"], s_from["lon"], s_to["lat"], s_to["lon"])
        track_km = float(row.distance)
        if geo_km > track_km + 5.0:
            geodesic_gt_track.append(
                {
                    "from": row.from_clean,
                    "to": row.to_clean,
                    "track_km": track_km,
                    "haversine_km": round(geo_km, 2),
                    "diff_km": round(geo_km - track_km, 2),
                }
            )
        if geo_km > 1.0 and (track_km / geo_km > 3.0):
            extreme_ratios.append(
                {
                    "from": row.from_clean,
                    "to": row.to_clean,
                    "track_km": track_km,
                    "haversine_km": round(geo_km, 2),
                }
            )

    geodesic_gt_track.sort(key=lambda x: -x["diff_km"])
    summary = {
        "irn_edges_rows": len(edges_df),
        "irn_unique_directed_edges": len(directed_set),
        "irn_reverse_edges_present_count": reverse_present,
        "irn_is_undirected_storage": reverse_present == 0,
        "edges_zero_or_neg_distance": zero_or_neg_dist,
        "edges_missing_station_in_ird": missing_endpoints,
        "edges_with_zero_zero_coords": zero_zero_endpoints,
        "edges_valid_coords_haversine_gt_track_by_5km": len(geodesic_gt_track),
        "edges_valid_coords_haversine_gt_track_top10": geodesic_gt_track[:10],
        "edges_track_gt_3x_haversine_count": len(extreme_ratios),
        "edges_track_gt_3x_haversine_sample": extreme_ratios[:10],
    }
    return summary, directed_set, undirected_set


def identify_north_india_candidates(
    trains_raw: list[dict],
    station_lookup: dict[str, dict],
    directed_edges: set[tuple[str, str]],
    undirected_edges: set[tuple[str, str]],
    rstgcn_routes_df: pd.DataFrame,
    rstgcn_delays_df: pd.DataFrame,
) -> tuple[dict, pd.DataFrame]:
    """Identify North India (UP/Bihar) candidate trains and check topology match."""
    rstgcn_route_trains = set(rstgcn_routes_df["trainNumber"].map(clean_train_number))
    rstgcn_delay_counts = rstgcn_delays_df["train"].map(clean_train_number).value_counts().to_dict()
    rstgcn_grouped = {
        clean_train_number(k): grp.sort_values("stnSerialNumber")["station_code"].map(clean_station_code).tolist()
        for k, grp in rstgcn_routes_df.groupby("trainNumber", sort=False)
    }

    ird_raw_total, ird_raw_undir_hits = 0, 0
    ird_halt_total, ird_halt_undir_hits = 0, 0
    candidates = []

    for t in trains_raw:
        t_no = clean_train_number(t.get("trainNumber"))
        raw_route = t.get("completeOrderedRoute") or []
        if len(raw_route) < 2:
            continue

        raw_codes = [clean_station_code(s.get("stationCode")) for s in raw_route]
        for a, b in zip(raw_codes[:-1], raw_codes[1:]):
            ird_raw_total += 1
            if (a, b) in undirected_edges:
                ird_raw_undir_hits += 1

        halts = extract_commercial_halts(raw_route)
        halt_codes = [clean_station_code(s.get("stationCode")) for s in halts]
        halt_pairs = max(0, len(halt_codes) - 1)
        train_halt_undir_hits = 0
        for a, b in zip(halt_codes[:-1], halt_codes[1:]):
            ird_halt_total += 1
            if (a, b) in undirected_edges:
                ird_halt_undir_hits += 1
                train_halt_undir_hits += 1

        # Prefer RSTGCN stop list when available for state/bbox stop count, else IRD commercial halts
        eval_codes = rstgcn_grouped.get(t_no, halt_codes)
        up_bihar_bbox_stops = 0
        up_labeled = 0
        bihar_labeled = 0
        invalid_coord_stops = 0
        for c in eval_codes:
            st = station_lookup.get(c, {})
            lat, lon = st.get("lat"), st.get("lon")
            if lat is None or lon is None or (lat == 0.0 and lon == 0.0):
                invalid_coord_stops += 1
            if is_in_up_bihar_bbox(lat, lon):
                up_bihar_bbox_stops += 1
            if st.get("state") == "Uttar Pradesh":
                up_labeled += 1
            elif st.get("state") == "Bihar":
                bihar_labeled += 1

        running_days = t.get("runningDays") or {}
        days_per_week = sum(1 for v in running_days.values() if v)

        # RSTGCN route edge match if present
        rst_codes = rstgcn_grouped.get(t_no, [])
        rst_pairs = max(0, len(rst_codes) - 1)
        rst_undir_hits = sum(1 for a, b in zip(rst_codes[:-1], rst_codes[1:]) if (a, b) in undirected_edges)

        if up_bihar_bbox_stops >= 5 or (up_labeled + bihar_labeled) >= 4:
            candidates.append(
                {
                    "train_number": t_no,
                    "train_name": (t.get("trainName") or "").strip(),
                    "train_type": (t.get("type") or "").strip(),
                    "source_code": clean_station_code((t.get("source") or {}).get("code")),
                    "dest_code": clean_station_code((t.get("destination") or {}).get("code")),
                    "days_per_week": days_per_week,
                    "overall_distance_km": t.get("overallDistanceKm"),
                    "ird_raw_points": len(raw_codes),
                    "ird_commercial_halts": len(halt_codes),
                    "rstgcn_stops": len(rst_codes),
                    "up_bihar_bbox_stops": up_bihar_bbox_stops,
                    "up_labeled_stops": up_labeled,
                    "bihar_labeled_stops": bihar_labeled,
                    "invalid_coord_stops": invalid_coord_stops,
                    "ird_halt_undir_edge_pct": round(100.0 * train_halt_undir_hits / halt_pairs, 1) if halt_pairs else 0.0,
                    "rstgcn_undir_edge_pct": round(100.0 * rst_undir_hits / rst_pairs, 1) if rst_pairs else 0.0,
                    "in_rstgcn_routes_sep2024": t_no in rstgcn_route_trains,
                    "rstgcn_sep2024_delay_rows": int(rstgcn_delay_counts.get(t_no, 0)),
                }
            )

    # Global RSTGCN train_routes_Sep2024 directed vs undirected edge check
    rst_total, rst_dir_hits, rst_undir_hits = 0, 0, 0
    for seq in rstgcn_grouped.values():
        for a, b in zip(seq[:-1], seq[1:]):
            rst_total += 1
            if (a, b) in directed_edges:
                rst_dir_hits += 1
            if (a, b) in undirected_edges:
                rst_undir_hits += 1

    cand_df = pd.DataFrame(candidates).sort_values(
        ["days_per_week", "up_bihar_bbox_stops", "rstgcn_sep2024_delay_rows"],
        ascending=[False, False, False],
    )
    summary = {
        "ird_total_trains": len(trains_raw),
        "ird_raw_consecutive_pairs": ird_raw_total,
        "ird_raw_undirected_edge_match_pct": round(100.0 * ird_raw_undir_hits / ird_raw_total, 2) if ird_raw_total else 0.0,
        "ird_commercial_halt_pairs": ird_halt_total,
        "ird_commercial_halt_undirected_match_pct": round(100.0 * ird_halt_undir_hits / ird_halt_total, 2) if ird_halt_total else 0.0,
        "rstgcn_routes_trains_count": len(rstgcn_route_trains),
        "rstgcn_routes_consecutive_pairs": rst_total,
        "rstgcn_routes_directed_match_pct": round(100.0 * rst_dir_hits / rst_total, 2) if rst_total else 0.0,
        "rstgcn_routes_undirected_match_pct": round(100.0 * rst_undir_hits / rst_total, 2) if rst_total else 0.0,
        "candidate_up_bihar_trains_count": len(cand_df),
        "candidate_daily_count": int((cand_df["days_per_week"] == 7).sum()),
    }
    return summary, cand_df


def main() -> None:
    with open(DATA_CACHE / "indian_railway_data" / "stations.json", "r", encoding="utf-8") as f:
        stations_raw = json.load(f)
    with open(DATA_CACHE / "indian_railway_data" / "trains.json", "r", encoding="utf-8") as f:
        trains_raw = json.load(f)
    with open(DATA_CACHE / "rstgcn" / "stations_zones_mapping.json", "r", encoding="utf-8") as f:
        zones_map = json.load(f)

    edges_df = pd.read_csv(DATA_CACHE / "rstgcn" / "IRN_edges.csv")
    rstgcn_routes_df = pd.read_csv(DATA_CACHE / "rstgcn" / "train_routes_Sep2024.csv")
    rstgcn_delays_df = pd.read_csv(DATA_CACHE / "rstgcn" / "train_routes_delays_Sep2024.csv")

    station_summary, station_lookup = audit_stations(stations_raw, zones_map)
    edge_summary, directed_edges, undirected_edges = audit_edges(edges_df, station_lookup)
    train_summary, cand_df = identify_north_india_candidates(
        trains_raw, station_lookup, directed_edges, undirected_edges, rstgcn_routes_df, rstgcn_delays_df
    )

    cand_df.to_csv(DATA_CACHE / "candidate_trains_up_bihar.csv", index=False)
    audit = {
        "stations": station_summary,
        "edges": edge_summary,
        "trains_and_candidates": train_summary,
    }
    save_json(audit, DATA_CACHE / "audit_trains_topology.json")
    print(json.dumps(audit, indent=2))
    print("\nTop 20 daily UP+Bihar candidate trains (ordered by UP/Bihar corridor stops & RSTGCN Sep2024 delay rows):")
    daily = cand_df[cand_df["days_per_week"] == 7]
    print(
        daily.head(20)[
            [
                "train_number",
                "train_name",
                "train_type",
                "source_code",
                "dest_code",
                "ird_commercial_halts",
                "rstgcn_stops",
                "up_bihar_bbox_stops",
                "rstgcn_undir_edge_pct",
                "rstgcn_sep2024_delay_rows",
            ]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
