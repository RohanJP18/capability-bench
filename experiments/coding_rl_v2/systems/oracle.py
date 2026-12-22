"""Bounded audit only. Enumerate every physical outage and rebuild loads from leases."""


def accepted_answers(request, rules):
    zones = request["zone"]
    current = {}
    waiting = []
    answers = []
    for tick, edits in request["events"]:
        waiting = [entry for entry in waiting if entry[0] > tick]
        updated = current.copy()
        tails = waiting.copy()
        for token, *lease in edits:
            if token in current:
                p, _, cpu, ram, lag = current[token]
                refresh = lease and lease[0] == p
                if lag > 0 and (rules["drain_on_refresh"] or not refresh):
                    tails.append((tick + lag, p, cpu, ram))
            if lease:
                updated[token] = lease
            else:
                updated.pop(token, None)

        overloads = set()
        for failure in {-1, *zones}:
            for dest, (cpu_cap, ram_cap) in enumerate(request["limit"]):
                if zones[dest] == failure:
                    continue
                cpu = ram = 0
                for _, node, cores, memory in tails:
                    if node == dest:
                        cpu += cores
                        ram += memory
                for host, spare, cores, memory, _ in updated.values():
                    if zones[host] == failure:
                        if spare == dest:
                            whole, frac = divmod(cores * rules["surge_percent"], 100)
                            cpu += whole + bool(frac)
                            ram += memory
                    elif host == dest:
                        cpu += cores
                        ram += memory
                if cpu > cpu_cap or ram > ram_cap:
                    overloads.add((dest, failure))
        if not overloads:
            current, waiting = updated, tails
        answers.append(overloads or {None})
    return answers
