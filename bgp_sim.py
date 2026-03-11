#!/usr/bin/env python3
"""bgp_sim - BGP path vector routing protocol simulator.

Usage: python bgp_sim.py [--demo]
"""
import sys
from collections import defaultdict

class BGPRoute:
    def __init__(self, prefix, next_hop, as_path, local_pref=100, med=0, origin="igp"):
        self.prefix = prefix
        self.next_hop = next_hop
        self.as_path = list(as_path)
        self.local_pref = local_pref
        self.med = med
        self.origin = origin  # igp < egp < incomplete
    def __repr__(self):
        return f"{self.prefix} via {self.next_hop} path={self.as_path} lp={self.local_pref} med={self.med}"

class BGPRouter:
    def __init__(self, asn, router_id):
        self.asn = asn
        self.router_id = router_id
        self.peers = {}  # peer_id -> BGPRouter
        self.rib_in = defaultdict(list)   # prefix -> [routes from peers]
        self.rib_loc = {}                  # prefix -> best route
        self.rib_out = defaultdict(list)   # prefix -> [routes to advertise]
        self.originated = set()
        self.log = []

    def add_peer(self, peer):
        self.peers[peer.router_id] = peer

    def originate(self, prefix):
        self.originated.add(prefix)
        route = BGPRoute(prefix, self.router_id, [self.asn])
        self.rib_loc[prefix] = route

    def receive_update(self, route, from_peer):
        # Loop detection: drop if own ASN in path
        if self.asn in route.as_path:
            self.log.append(f"[AS{self.asn}] DROP {route.prefix} — loop (own ASN in path)")
            return False
        new_route = BGPRoute(route.prefix, from_peer.router_id,
                            [self.asn] + route.as_path, route.local_pref, route.med, route.origin)
        self.rib_in[route.prefix].append(new_route)
        self.log.append(f"[AS{self.asn}] RECV {route.prefix} from AS{from_peer.asn} path={new_route.as_path}")
        return True

    def best_path_selection(self):
        origin_rank = {"igp": 0, "egp": 1, "incomplete": 2}
        for prefix in set(list(self.rib_in.keys()) + list(self.rib_loc.keys())):
            candidates = list(self.rib_in.get(prefix, []))
            if prefix in self.originated:
                candidates.append(BGPRoute(prefix, self.router_id, [self.asn]))
            if not candidates:
                continue
            best = min(candidates, key=lambda r: (
                -r.local_pref,           # 1. Highest local pref
                len(r.as_path),          # 2. Shortest AS path
                origin_rank.get(r.origin, 2),  # 3. Origin type
                r.med,                   # 4. Lowest MED
                r.next_hop,              # 5. Lowest next-hop (tiebreak)
            ))
            old = self.rib_loc.get(prefix)
            if old is None or best.as_path != old.as_path:
                self.log.append(f"[AS{self.asn}] BEST {prefix}: path={best.as_path}")
            self.rib_loc[prefix] = best

    def advertise(self):
        updates = []
        for prefix, route in self.rib_loc.items():
            for pid, peer in self.peers.items():
                if peer.asn not in route.as_path:  # Don't send back to origin
                    updates.append((peer, BGPRoute(prefix, self.router_id, route.as_path,
                                                   route.local_pref, route.med, route.origin)))
        return updates

def simulate(routers, rounds=3):
    for r in range(rounds):
        print(f"\n--- Round {r+1} ---")
        all_updates = []
        for router in routers:
            all_updates.extend(router.advertise())
        if not all_updates:
            print("  Converged!")
            break
        for peer, route in all_updates:
            sender = next(r for r in routers if r.router_id == route.next_hop)
            peer.receive_update(route, sender)
        for router in routers:
            router.best_path_selection()

def main():
    print("=== BGP Path Vector Routing Simulator ===")
    # Build topology: AS1--AS2--AS3, AS1--AS4--AS3 (two paths)
    r1 = BGPRouter(1, "10.0.0.1"); r2 = BGPRouter(2, "10.0.0.2")
    r3 = BGPRouter(3, "10.0.0.3"); r4 = BGPRouter(4, "10.0.0.4")
    r1.add_peer(r2); r2.add_peer(r1)
    r2.add_peer(r3); r3.add_peer(r2)
    r1.add_peer(r4); r4.add_peer(r1)
    r4.add_peer(r3); r3.add_peer(r4)
    # AS1 originates 192.168.1.0/24
    r1.originate("192.168.1.0/24")
    # AS3 originates 10.10.0.0/16
    r3.originate("10.10.0.0/16")
    print(f"\nTopology: AS1--AS2--AS3, AS1--AS4--AS3")
    print(f"AS1 originates 192.168.1.0/24, AS3 originates 10.10.0.0/16")
    simulate([r1, r2, r3, r4], rounds=5)
    print(f"\n--- Final RIBs ---")
    for r in [r1, r2, r3, r4]:
        print(f"\nAS{r.asn} ({r.router_id}):")
        for prefix, route in sorted(r.rib_loc.items()):
            print(f"  {route}")
    print(f"\n--- Event Log (AS3) ---")
    for entry in r3.log:
        print(f"  {entry}")

if __name__ == "__main__":
    main()
