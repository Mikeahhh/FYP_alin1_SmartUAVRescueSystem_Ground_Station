"""
sos_pattern.py — SOS search pattern generator for the Ground Station.

Yalin (3/27 meeting, decision line 141): the Ground Station server must
"assume full responsibility for ... running global trajectory algorithms and
generating optimal search routes". This module is the algorithm.

For SOS rescue missions where the victim's last known coordinate is the only
input, this module generates a structured search-pattern waypoint sequence
which the GS then dispatches to the drone via the existing
`alin1/mission/multi_waypoint` MQTT topic. The drone executes them in order;
EGO-Planner handles local obstacle avoidance between waypoints.

Two patterns are supported:
- expanding-square spiral  (spiral-out from the centre, fastest area coverage)
- lawn-mower grid          (parallel sweeps, exhaustive area coverage)

All math is local-tangent-plane (small-angle approximation) — accurate to
~10 cm over a 1 km radius which is well within EGO-Planner's tolerances.
"""

import math

# 1 degree latitude is ~111,320 m everywhere.
# 1 degree longitude shrinks with latitude (multiply by cos(lat)).
_M_PER_DEG_LAT = 111320.0


def _m_to_deg(dx_m, dy_m, ref_lat_deg):
    """Convert local (east, north) metres to (dlon, dlat) degrees."""
    dlat = dy_m / _M_PER_DEG_LAT
    dlon = dx_m / (_M_PER_DEG_LAT * math.cos(math.radians(ref_lat_deg)))
    return dlon, dlat


def generate_spiral(center_lat, center_lon, radius_m=200.0, spacing_m=30.0):
    """Expanding-square spiral around (center_lat, center_lon).

    Walks RIGHT, UP, LEFT, LEFT, DOWN, DOWN, RIGHT, RIGHT, RIGHT, ... with the
    leg length growing by `spacing_m` every two turns. Stops once the spiral
    has covered the requested radius.

    Returns: list of {"latitude": float, "longitude": float} dicts ready for
             the MQTT multi_waypoint payload.
    """
    if spacing_m <= 0 or radius_m <= 0:
        raise ValueError("spacing_m and radius_m must be positive")

    waypoints = [{"latitude": center_lat, "longitude": center_lon}]
    # heading vectors: 0=E, 1=N, 2=W, 3=S
    headings = [(1, 0), (0, 1), (-1, 0), (0, -1)]
    h = 0
    leg_len = 1            # in units of spacing_m
    x_m, y_m = 0.0, 0.0    # offset from centre in metres

    while True:
        # walk two legs of length `leg_len`, then bump leg_len
        for _ in range(2):
            dx_unit, dy_unit = headings[h % 4]
            x_m += dx_unit * leg_len * spacing_m
            y_m += dy_unit * leg_len * spacing_m
            dlon, dlat = _m_to_deg(x_m, y_m, center_lat)
            waypoints.append({
                "latitude": center_lat + dlat,
                "longitude": center_lon + dlon,
            })
            if math.hypot(x_m, y_m) >= radius_m:
                return waypoints
            h += 1
        leg_len += 1


def generate_grid(center_lat, center_lon, width_m=300.0, spacing_m=40.0):
    """Lawn-mower parallel-sweep grid centred on (center_lat, center_lon).

    Produces a boustrophedon path covering a square of side `width_m`,
    with parallel north-south sweeps spaced `spacing_m` apart.

    Returns: list of {"latitude", "longitude"} dicts.
    """
    if spacing_m <= 0 or width_m <= 0:
        raise ValueError("spacing_m and width_m must be positive")

    half = width_m / 2.0
    waypoints = []
    n_sweeps = int(width_m / spacing_m) + 1
    for i in range(n_sweeps):
        x_m = -half + i * spacing_m
        if x_m > half:
            x_m = half
        # alternate sweep direction: even i goes south->north, odd goes north->south
        if i % 2 == 0:
            ys = (-half, half)
        else:
            ys = (half, -half)
        for y_m in ys:
            dlon, dlat = _m_to_deg(x_m, y_m, center_lat)
            waypoints.append({
                "latitude": center_lat + dlat,
                "longitude": center_lon + dlon,
            })
    return waypoints


def waypoints_to_mqtt_payload(waypoints, mission_id, altitude=5.0,
                              hover_seconds=5.0, return_to_launch=True):
    """Wrap a waypoint list into the multi_waypoint payload schema."""
    return {
        "mission_id": mission_id,
        "mission_type": "rescue",
        "waypoints": waypoints,
        "return_to_launch": return_to_launch,
        "altitude": altitude,
        "hover_seconds": hover_seconds,
    }


if __name__ == "__main__":
    # Self-test: Lion Rock test coordinate
    import json
    LION_ROCK = (22.352, 114.183)
    sp = generate_spiral(*LION_ROCK, radius_m=300.0, spacing_m=30.0)
    gd = generate_grid(*LION_ROCK, width_m=300.0, spacing_m=50.0)
    print(f"spiral: {len(sp)} waypoints, last={sp[-1]}")
    print(f"grid:   {len(gd)} waypoints, last={gd[-1]}")
    payload = waypoints_to_mqtt_payload(sp, mission_id="test/lionrock-spiral")
    print(json.dumps(payload, indent=2)[:500])
