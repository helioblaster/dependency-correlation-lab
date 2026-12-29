"""Correlate fictional service observations without claiming causal diagnosis."""
import argparse
from datetime import datetime, timezone
import itertools
import json
import sys
from pathlib import Path

def require(condition, message):
    if not condition:
        raise ValueError(message)

def timestamp(value):
    require(isinstance(value, str), "horário inválido")
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(t.tzinfo is not None, "horário precisa de fuso")
    return t.astimezone(timezone.utc)

def valid_name(value):
    return isinstance(value, str) and 0 < len(value) <= 80 and value.strip() == value

def correlate(doc, window):
    require(isinstance(doc, dict) and set(doc) == {"dependencies", "events"}, "documento inválido")
    graph, rows = doc["dependencies"], doc["events"]
    require(isinstance(graph, dict) and 0 < len(graph) <= 100, "dependências inválidas")
    require(isinstance(rows, list) and len(rows) <= 5000, "eventos inválidos")
    for s, deps in graph.items():
        require(valid_name(s) and isinstance(deps, list), "serviço inválido")
        require(all(valid_name(d) and d in graph for d in deps), "dependência desconhecida")
        require(len(set(deps)) == len(deps), "dependência repetida")
    ancestor = {}
    def visit(s, visiting):
        require(s not in visiting, "dependência cíclica")
        if s not in ancestor:
            a = set(graph[s])
            for d in graph[s]:
                a |= visit(d, visiting | {s})
            ancestor[s] = a
        return ancestor[s]
    for s in graph:
        visit(s, set())
    descendants = {s: sorted(d for d in graph if s in ancestor[d]) for s in graph}
    ids, duplicate = {}, 0
    for row in rows:
        require(isinstance(row, dict) and set(row) == {"id", "service", "at", "state"}, "evento inválido")
        eid, service, state = row["id"], row["service"], row["state"]
        require(valid_name(eid) and valid_name(service) and service in graph, "identidade inválida")
        require(state in ("UP", "DOWN"), "estado inválido")
        event = (timestamp(row["at"]), service, state)
        if eid in ids:
            require(ids[eid] == event, "ID conflitante: " + eid)
            duplicate += 1
        else:
            ids[eid] = event
    ordered = sorted((t, s, state, eid) for eid, (t, s, state) in ids.items())
    active, findings = {}, []
    for t, group in itertools.groupby(ordered, key=lambda row: row[0]):
        # Atomic observations at equal timestamps; no arbitrary chronological order.
        batch = {}
        for _, service, state, eid in group:
            if service in batch:
                require(batch[service][0] == state, "estados conflitantes no mesmo instante")
                batch[service][1].append(eid)
            else:
                batch[service] = (state, [eid])
        for s, (state, _) in batch.items():
            if state == "UP":
                active.pop(s, None)
        new = {s: sorted(eids) for s, (state, eids) in batch.items()
               if state == "DOWN" and s not in active}
        for s, eids in sorted(new.items()):
            candidate, simultaneous, older = [], [], []
            for d in sorted(ancestor[s]):
                if d in new:
                    simultaneous.append({"service": d, "events": new[d]})
                elif d in active:
                    start, evidence = active[d]
                    item = {"service": d, "events": evidence,
                            "lag_seconds": (t-start).total_seconds()}
                    if item["lag_seconds"] <= window:
                        candidate.append(item)
                    else:
                        older.append(item)
            label = ("AMBIGUOUS" if simultaneous or len(candidate) > 1
                     else "HYPOTHESIS" if candidate else "UNEXPLAINED")
            findings.append({"service": s, "at": t.isoformat(), "events": eids,
                             "assessment": label, "prior_candidates": candidate,
                             "simultaneous": simultaneous, "older_active": older,
                             "potential_dependents": descendants[s]})
        for s, eids in new.items():
            active[s] = t, eids
    return {"window_seconds": window, "unique_events": len(ids),
            "duplicates": duplicate, "findings": findings}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path)
    parser.add_argument("--window", type=int, default=120)
    args = parser.parse_args()
    try:
        require(1 <= args.window <= 86400, "janela fora de 1..86400s")
        with args.scenario.open("rb") as f:
            raw = f.read(1_000_001)
        require(len(raw) <= 1_000_000, "arquivo grande demais")
        print(json.dumps(correlate(json.loads(raw), args.window), ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError, OverflowError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
