"""Simulator-to-webhook bridge (Issue #4, design/11_SPRINT2_READINESS.md section 2).

Joins the simulated space hop (detection -> link queue -> downlink, basis
``simulated``) to the ground delivery service (basis ``wall_clock``) without
changing the Event Object contract v0.1.0 (owner decision on #12: D2 = A,
D5 = A). The two time bases are never combined into one duration; the bridge
only validates their ordering. Results are controlled simulation results, not
mission measurements.
"""

from orbital_edge.bridge.space_hop import BridgeOrderingError, check_ground_start_order, project_space_hop

__all__ = ["BridgeOrderingError", "check_ground_start_order", "project_space_hop"]
