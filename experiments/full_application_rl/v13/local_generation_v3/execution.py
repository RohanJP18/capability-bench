"""Bounded local receipt checks shared by the fixed operator and cold replay."""

from copy import deepcopy

from . import decode, digest, encode, key, need, require, valid_id

MAX_WALL_NS = 155_000_000_000
MAX_DATA = 8 << 20


class ReceiptBook:
    """Enforce exact request binding and one physical receipt per nonce."""

    def __init__(self):
        self.claimed = {}
        self.receipts = {}

    def claim(self, request):
        require(
            type(request) is dict and set(request) >= {"nonce", "subject", "domain"},
            "invalid physical request",
        )
        nonce = request["nonce"]
        require(
            type(nonce) is str
            and len(nonce) == 32
            and all(char in "0123456789abcdef" for char in nonce),
            "invalid physical nonce",
        )
        require(valid_id(request["subject"]), "invalid physical subject")
        require(type(request["domain"]) is str and bool(request["domain"]), "invalid domain")
        need(nonce not in self.claimed, "physical nonce already claimed")
        frozen = decode(encode(request))
        self.claimed[nonce] = (frozen, digest(encode(frozen)))
        return nonce

    def accept(self, request, result):
        require(type(request) is dict, "invalid physical request")
        nonce = request.get("nonce")
        require(type(nonce) is str, "invalid physical nonce")
        need(nonce in self.claimed, "receipt has no durable claim")
        original, fingerprint = self.claimed[nonce]
        require(digest(encode(request)) == fingerprint, "receipt request substitution")
        need(nonce not in self.receipts, "physical receipt already consumed")
        require(
            type(result) is dict and set(result) == {"wall", "data"}, "invalid physical receipt"
        )
        wall = result["wall"]
        require(type(wall) is int and 0 < wall <= MAX_WALL_NS, "physical wall limit exceeded")
        data = result["data"]
        require(type(data) is dict, "invalid physical data")
        raw = encode(data)
        require(len(raw) < MAX_DATA, "physical data limit exceeded")
        receipt = {
            "request": deepcopy(original),
            "wall": wall,
            "data": decode(raw),
            "receipt_id": key("physical-receipt", [fingerprint, wall, digest(raw)]),
        }
        self.receipts[nonce] = receipt
        return deepcopy(receipt)


def family_limits(family, enrolled_snapshots, edit_rows):
    """Apply one inherited prefix to validated edits from enrolled sources.

    The caller authenticates snapshots and supplies edits from their reached
    sites. Provenance is indexed by the canonical encoding of the full edit.
    """
    from ..local_generation_v2 import interventions

    sources = {}
    for source in enrolled_snapshots:
        require(source.record["plan"]["origin"] == family, "snapshot belongs to another family")
        require(valid_id(source.id) and source.id not in sources, "invalid or duplicate snapshot")
        sources[source.id] = source
    edits = {}
    origins = {}
    for sid, edit in edit_rows:
        require(sid in sources, "unregistered edit source")
        before, _ = interventions._replacement(edit)
        path, start, end = edit[:3]
        raw = sources[sid].files.get(path)
        require(isinstance(raw, bytes) and raw[start:end] == before, "source preimage mismatch")
        wire = encode(edit)
        edits[wire] = edit
        origins.setdefault(wire, set()).add(sid)
    prefix = interventions.limits(family, edits.values())
    prefix["provenance"] = [[edits[wire], sorted(origins[wire])] for wire in sorted(edits)]
    return prefix


def family_expand(study, family, registrations, sources, paths, edit_rows, reached):
    """Expand authenticated activation paths under one family-wide visit budget.

    registrations includes every prospective outcome. sources and reached are
    the eligible sources and their validated activations from the caller.
    """
    from collections import Counter
    from math import prod

    from ..local_generation_v2 import interventions as inherited

    limits = family_limits(family, sources, edit_rows)
    origins = {encode(edit): set(ids) for edit, ids in limits["provenance"]}
    unique = {encode(path): path for path in paths}
    multiplicities = Counter(map(encode, paths))
    require(len(unique) <= 100000 and unique.keys() == reached.keys(), "invalid path roster")
    source_ids = {source.id for source in sources}
    ranges, visits, counts, suffixes = [], [], [], []
    skipped = [0, 0]
    axes = {}
    for pos, (wire, path) in enumerate(sorted(unique.items())):
        profile, endpoint, steps = path
        sid = endpoint[0]
        require(sid in source_ids and type(profile) is int and profile in (0, 1), "invalid path")
        names = [step[0][1] for step in steps]
        require(len(names) in (2, 3) and len(names) == len(set(names)), "invalid path steps")
        files, roots = [], []
        for fn, *_ in steps:
            source_id, name, _, start, end = fn
            require(source_id == sid, "path crosses snapshots")
            column = [
                edit
                for edit in limits["files"].get(name, ())
                if sid in origins[encode(edit)]
                and tuple(edit[:3]) in reached[wire]
                and start <= edit[1] < edit[2] <= end
            ]
            root = inherited.key("axis", column)
            axes[root] = column
            roots.append(root)
            files.append(inherited.key("file", [sid, name]))
        columns = [axes[root] for root in roots]
        sizes = list(map(len, columns))
        total = prod(sizes)
        take = min(total, 10000 - len(visits))
        counts.append(multiplicities[wire])
        ranges.append([path, files, roots, sizes, take, total])
        visits.extend([pos, rank, inherited.materialize(columns, rank)] for rank in range(take))
        if take < total:
            skipped[profile] += total - take
            suffixes.append([path, take, total])
    ranges_id = inherited.key("ranges", ranges)
    roster_id = key("family-roster", [study, sorted(registrations, key=encode)])
    return dict(
        axes=axes,
        log=ranges,
        ranges=ranges_id,
        visits=visits,
        multiplicity=counts,
        excess=limits["excess"],
        skipped=skipped,
        suffixes=suffixes,
        suffix_root=key("family-suffix", [roster_id, ranges_id, counts, suffixes]),
    )


def _prospective(enrollment, packages, verify, actors):
    """Authenticate the complete pre-bootstrap roster and every fixed outcome slot."""
    from ..local_generation_v2 import intake

    require(type(enrollment) is dict, "invalid prospective enrollment")
    require(
        set(enrollment) == {"study", "producer", "families", "registrations", "slots"},
        "invalid prospective enrollment fields",
    )
    require(valid_id(enrollment["study"]) and valid_id(enrollment["producer"]))
    intake._actor(verify, actors, "coordinator", "enrollment", enrollment)
    registrations = enrollment["registrations"]
    require(type(registrations) is list and registrations, "empty registration roster")
    ids = [intake.key("registration", record) for record in registrations]
    require(len(ids) == len(set(ids)), "duplicate registration")
    need(type(packages) is dict and set(packages) == set(ids), "incomplete snapshot outcomes")
    slots = enrollment["slots"]
    require(type(slots) is list and len(slots) == len(ids), "incomplete bootstrap slots")
    slot_by_id = {}
    for row in slots:
        require(type(row) is list and len(row) == 3, "invalid bootstrap slot row")
        rid, bootstrap_slots, baseline_slots = row
        require(rid in ids and rid not in slot_by_id, "unknown or duplicate slot registration")
        for values in (bootstrap_slots, baseline_slots):
            require(
                type(values) is list
                and len(values) == 2
                and all(valid_id(value) for value in values)
                and len(set(values)) == 2,
                "invalid reserved repeat slots",
            )
        slot_by_id[rid] = (bootstrap_slots, baseline_slots)
    require(set(slot_by_id) == set(ids), "missing reserved slot")

    records, sources, outcomes = [], [], []
    seen_nonces = set()
    source_by_id = {}
    for rid, registration in zip(ids, registrations, strict=True):
        package = packages[rid]
        require(
            type(package) is dict
            and set(package) == {"registration", "bootstrap", "baseline", "slots"},
            "invalid snapshot outcome package",
        )
        require(encode(package["registration"]) == encode(registration), "registration mismatch")
        require(package["slots"] == list(slot_by_id[rid]), "outcome slot mismatch")
        intake._fields(package, "registration bootstrap baseline slots")
        # _eligibility independently replays both bootstrap repeats and the baseline. It
        # returns failed bootstrap outcomes as a source with ok=False; keep that row.
        source, healthy = intake._eligibility(
            {key: package[key] for key in ("registration", "bootstrap", "baseline")},
            verify,
            actors,
            seen_nonces,
        )
        need(source.id == registration["row"]["approval"], "snapshot approval mismatch")
        require(source.id not in source_by_id, "duplicate snapshot source")
        source_by_id[source.id] = source
        records.append({key: package[key] for key in ("registration", "bootstrap", "baseline")})
        sources.append(source)
        outcomes.append(
            [rid, source.id, "healthy" if healthy else "failed", key("snapshot-outcome", package)]
        )

    # Enrollment family rows are ordered and exhaustive. The first registration is
    # the immutable anchor; additional snapshots never become placement rows.
    families = enrollment["families"]
    require(type(families) is list and families, "empty family roster")
    flattened, anchors, anchor_records = [], [], []
    family_by_origin = {}
    normalized_origins = set()
    for family_row in families:
        require(
            type(family_row) is dict and set(family_row) == {"origin", "anchor", "snapshots"},
            "invalid family enrollment row",
        )
        origin, anchor, members = (
            family_row["origin"],
            family_row["anchor"],
            family_row["snapshots"],
        )
        intake._origin(origin)
        require(origin.casefold() not in normalized_origins, "duplicate canonical family origin")
        normalized_origins.add(origin.casefold())
        require(type(origin) is str and type(members) is list and len(members) >= 2)
        require(members and members[0] == anchor and len(members) == len(set(members)))
        require(all(member in ids for member in members), "unregistered family member")
        require(anchor not in anchors, "duplicate anchor")
        anchor_reg = registrations[ids.index(anchor)]
        require(anchor_reg["row"]["origin"] == origin, "anchor origin mismatch")
        require(origin not in family_by_origin, "duplicate family origin")
        family_by_origin[origin] = members
        anchors.append(anchor)
        flattened.extend(members)
        anchor_records.append(records[ids.index(anchor)])
        for member in members:
            reg = registrations[ids.index(member)]
            require(reg["row"]["origin"] == origin, "cross-family registration")
    require(flattened == ids, "registration order differs from family order")

    # Validate each full DAG and the union parent map before inherited placement.
    parent_map = {}
    oid_owners = {}
    total = 0
    for registration, source in zip(registrations, sources, strict=True):
        graph = source.ancestry
        intake._graph(source.record["oid"], graph)
        require(source.record["graph"] == intake.lg1.key("ancestry", graph), "ancestry drift")
        total += len(graph)
        need(total <= intake._PAIRS, "union ancestry budget")
        origin = registration["row"]["origin"]
        for oid, parents in graph.items():
            previous = parent_map.setdefault(oid, parents)
            require(previous == parents, "shared revision parent conflict")
            oid_owners.setdefault(oid, []).append(source)
    # Family components are computed across all snapshots, not only anchors.
    names = list(family_by_origin)
    parent = list(range(len(names)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    owner = {}
    for index, origin in enumerate(names):
        for oid in set().union(
            *(
                source.ancestry.keys()
                for source, reg in zip(sources, registrations, strict=True)
                if reg["row"]["origin"] == origin
            )
        ):
            a = root(index)
            b = root(owner.setdefault(oid, index))
            parent[max(a, b)] = min(a, b)
    roles_by_component = {}
    for index, origin in enumerate(names):
        role = registrations[ids.index(family_by_origin[origin][0])]["prior"]["role"]
        component = root(index)
        if component in roles_by_component:
            require(roles_by_component[component] == role, "ancestry crosses prior roles")
        else:
            roles_by_component[component] = role
        for rid in family_by_origin[origin]:
            require(
                registrations[ids.index(rid)]["prior"]["role"] == role,
                "snapshot prior role differs from anchor",
            )
    origins_by_component = {}
    for index, origin in enumerate(names):
        origins_by_component.setdefault(root(index), set()).add(origin)
    tainted_origins = {
        origin
        for component_origins in origins_by_component.values()
        if len(component_origins) > 1
        for origin in component_origins
    }
    from ..history import _git

    for oid, owners in oid_owners.items():
        if len(owners) < 2:
            continue
        raw_commits = []
        owners_by_origin = {}
        for source in owners:
            origin = source.record["plan"]["origin"]
            owners_by_origin.setdefault(origin, source)
        for origin, source in owners_by_origin.items():
            bare, _ = intake._bare(intake.ROOT, origin, source.record["oid"])
            raw_commits.append(_git(bare, "cat-file", "commit", oid))
        require(
            all(raw == raw_commits[0] for raw in raw_commits[1:]),
            "shared revision bytes conflict",
        )
    return (
        ids,
        records,
        sources,
        outcomes,
        anchor_records,
        family_by_origin,
        parent_map,
        tainted_origins,
    )


def place_family(enrollment, packages, verify, actors):
    """Place one inherited seat per family after authenticating the complete snapshot union."""
    from ..local_generation_v2 import intake

    (
        ids,
        records,
        sources,
        outcomes,
        anchor_records,
        family_map,
        parent_map,
        tainted_origins,
    ) = _prospective(enrollment, packages, verify, actors)
    need(not tainted_origins, "cross-family ancestry quarantine")
    healthy = {outcome[1] for outcome in outcomes if outcome[2] == "healthy"}
    for members in family_map.values():
        member_sources = [sources[ids.index(rid)] for rid in members]
        need(
            sum(source.id in healthy for source in member_sources) >= 2,
            "family lacks two healthy snapshots",
        )
    # Exactly one record per enrolled anchor reaches the inherited ranking function.
    roles, proof = intake._place(anchor_records, verify, actors)
    role_by_registration = {row[0]: row[3] for row in roles["slots"]}
    require(len(role_by_registration) == len(roles["slots"]), "duplicate inherited placement slot")
    expected_anchors = {record["registration"]["row"]["approval"] for record in anchor_records}
    require(set(role_by_registration) <= expected_anchors, "placement added an unregistered anchor")
    require(type(proof) is list and len(proof) == 3, "incomplete inherited placement proof")
    dispositions = {row[0]: row[1] for row in proof[2]}
    require(set(dispositions) == expected_anchors, "inherited placement omitted an anchor outcome")
    family_roles = []
    for origin, members in family_map.items():
        anchor = members[0]
        anchor_source = records[ids.index(anchor)]["registration"]["row"]["approval"]
        disposition = dispositions[anchor_source]
        assigned = role_by_registration.get(anchor_source)
        require((disposition == "placed") == (assigned is not None), "anchor disposition mismatch")
        family_roles.append([origin, anchor, assigned, disposition, members])
    registration_rows = [
        [
            rid,
            record["registration"]["row"]["origin"],
            record["registration"]["prior"]["role"],
            outcome[2],
        ]
        for rid, record, outcome in zip(ids, records, outcomes, strict=True)
    ]
    result = {
        "study": enrollment["study"],
        "enrollment_id": key("enrollment", enrollment),
        "catalogue_id": key(
            "catalogue", [key("enrollment", enrollment), [packages[rid] for rid in ids]]
        ),
        "placement": roles,
        "placement_proof": proof,
        "families": family_roles,
        "outcomes": outcomes,
        "registrations": registration_rows,
        "union_ancestry": key(
            "family-ancestry-union", sorted([oid, links] for oid, links in parent_map.items())
        ),
    }
    result["placement_id"] = key("family-placement", result)
    return result


def family_nominations(
    enrollment,
    packages,
    routes_by_snapshot,
    read,
    lineage,
    verify,
    actors,
    *,
    parents=None,
):
    """Validate source-local activations, then reduce one family-wide visit stream."""
    from collections import Counter, defaultdict

    from ..local_generation_v2 import intake, interventions

    ids, records, sources, outcomes, _, family_map, _, tainted_origins = _prospective(
        enrollment, packages, verify, actors
    )
    need(not tainted_origins, "cross-family ancestry quarantine")
    require(
        type(routes_by_snapshot) is dict
        and set(routes_by_snapshot) == {source.id for source in sources}
    )
    require(type(lineage) is list and lineage)
    require(all(interventions._identity(value) for value in lineage), "invalid public lineage")
    parents = {} if parents is None else parents
    source_ids = {source.id for source in sources}
    require(type(parents) is dict and set(parents) <= source_ids)
    by_id = {source.id: source for source in sources}
    healthy = {outcome[1] for outcome in outcomes if outcome[2] == "healthy"}
    result = {}
    for origin, member_ids in family_map.items():
        member_sources = [
            by_id[records[ids.index(rid)]["registration"]["row"]["approval"]] for rid in member_ids
        ]
        need(
            member_sources[0].id in healthy, "failed anchor cannot be replaced by another snapshot"
        )
        healthy_members = [source for source in member_sources if source.id in healthy]
        need(len(healthy_members) >= 2, "family lacks two healthy snapshots")
        routes_by_path = defaultdict(list)
        reached = defaultdict(set)
        pending = []
        proofs = {}
        unbound = []
        counts_by_source = {}
        edit_rows = []
        family_route_bytes = 0
        for source in member_sources:
            sid = source.id
            source_sites = set()
            routes = routes_by_snapshot[sid]
            require(type(routes) is list, "invalid snapshot route list")
            family_route_bytes += 2 + max(0, len(routes) - 1)
            need(family_route_bytes <= 8 << 20, "family route roster exceeds 8 MiB")
            for route in routes:
                family_route_bytes += len(encode(route))
                need(family_route_bytes <= 8 << 20, "family route roster exceeds 8 MiB")
            counts = Counter(map(encode, routes))
            counts_by_source[sid] = counts
            if sid not in healthy:
                require(not routes, "failed snapshot has nominations")
                continue
            graph = interventions.paths(source)
            require(not graph["overflow"], "withheld family")
            known = {encode(path) for path in graph["paths"]}
            standard, extra = interventions._inventory(source)
            parent_source = parents.get(sid)
            history = (
                None
                if parent_source is None
                else interventions._verified_parent(source, parent_source, read)
            )
            source_pending = []
            for wire in sorted(counts):
                route = decode(wire)
                behavior, subject, route_origin, arg, node, issue = route
                require(subject == sid and route_origin in ("H", "B", "D"), "route source mismatch")
                index = read(route)
                require(type(index) is list, "invalid activation index")
                if not index:
                    unbound.append([route, counts[wire]])
                for activation in index:
                    sites = interventions._activation(
                        source, route, activation, known, standard, extra, parent_source, read
                    )
                    proof = interventions.key("activation", activation)
                    proofs[proof] = activation
                    entry = (source, route, proof, sites, history)
                    if route_origin == "D":
                        path = activation["path"]
                        path_wire = encode(path)
                        reached[path_wire].update(sites)
                        source_sites.update(sites)
                        routes_by_path[path_wire].append(entry)
                    else:
                        source_pending.append(entry)
            source_sites.update(*(entry[3] for entry in source_pending))
            for site in source_sites:
                edit_rows.extend(
                    (sid, edit) for edit in (*standard.get(site, ()), *extra.get(site, ()))
                )
            pending.extend(source_pending)
        path_roster = [
            decode(wire) for wire, entries in routes_by_path.items() for _entry in entries
        ]
        limits = family_limits(origin, member_sources, edit_rows)
        permitted_by_source = {}
        for edit, source_ids in limits["provenance"]:
            permitted_by_source.setdefault(encode(edit), set()).update(source_ids)
        stream = family_expand(
            enrollment["study"],
            origin,
            enrollment["registrations"],
            member_sources,
            path_roster,
            edit_rows,
            {wire: frozenset(sites) for wire, sites in reached.items()},
        )
        associations = []
        by_proof = {proof: row for proof, row in proofs.items()}

        def submit(entry, edits, position, output, proof_rows, route_counts):
            source, route, proof, sites, history = entry
            if route[2] != "H" and not all(tuple(edit[:3]) in sites for edit in edits):
                return False
            require(len(output) < 100000, "family association limit")
            files = interventions.variant(
                source, route[2], edits, 0, parent=history if route[2] == "H" else None
            )
            public = intake.starter(source, files)
            cid = interventions._candidate(route, public, edits, lineage)
            output.append(
                dict(
                    cid=cid,
                    route=route,
                    edits=edits,
                    profile=proof_rows[proof]["profile"],
                    proof=proof,
                    position=position,
                    starter=public,
                    lineage=lineage,
                    multiplicity=route_counts[source.id][encode(route)],
                )
            )
            return True

        for entry in pending:
            source, route, _, _, history = entry
            if route[2] == "H":
                submit(
                    entry,
                    interventions.hunks(source.files, history),
                    [],
                    associations,
                    by_proof,
                    counts_by_source,
                )
            else:
                for edits in limits["files"].values():
                    for edit in edits:
                        if source.id in permitted_by_source.get(encode(edit), set()):
                            submit(entry, [edit], [], associations, by_proof, counts_by_source)
        missed = []
        for position, rank, edits in stream["visits"]:
            path_wire = encode(stream["log"][position][0])
            matched = False
            for entry in routes_by_path[path_wire]:
                matched |= submit(
                    entry, edits, [position, rank], associations, by_proof, counts_by_source
                )
            if not matched:
                missed.append([position, rank])
        frozen = interventions._freeze(origin, associations)
        frozen.update(stream=stream, proofs=proofs, unbound=unbound, unwitnessed=missed)
        result[origin] = frozen
    catalogue_id = key("catalogue", [key("enrollment", enrollment), [packages[rid] for rid in ids]])
    return {
        "enrollment_id": key("enrollment", enrollment),
        "catalogue_id": catalogue_id,
        "families": result,
    }


def generate_task_packages(nominations, manifests, verify_rater, templates_by_family):
    """Expand a finite family template registry, then freeze exact task packages."""
    from .assembly import (
        assemble_task_packages,
        expand_task_templates,
        validate_public_task_variants,
    )

    require(
        type(nominations) is dict
        and set(nominations) == {"enrollment_id", "catalogue_id", "families"}
        and valid_id(nominations["enrollment_id"])
        and valid_id(nominations["catalogue_id"]),
        "invalid frozen nomination result",
    )
    template_assignment = expand_task_templates(nominations["families"], templates_by_family)
    require(type(manifests) is dict, "invalid task evidence roster")
    need(
        set(manifests) == set(template_assignment["contracts"]),
        "task evidence does not exactly cover template instances",
    )
    effective_manifests = {}
    for candidate_id, manifest in manifests.items():
        require(type(manifest) is dict, "invalid task evidence manifest")
        rendered = template_assignment["contracts"][candidate_id]
        if "task_contract" in manifest:
            need(
                manifest["task_contract"] == rendered,
                "task manifest differs from template output",
            )
            effective_manifests[candidate_id] = manifest
        else:
            effective_manifests[candidate_id] = {"task_contract": rendered, **manifest}
    packages = assemble_task_packages(nominations["families"], effective_manifests, verify_rater)
    public_variant_root = validate_public_task_variants(
        [row["task_contract"] for row in packages["packages"]]
    )
    selected_order = [
        [family_id, row["cid"]]
        for family_id, family in nominations["families"].items()
        for row in family["selected"]
    ]
    body = {
        "enrollment_id": nominations["enrollment_id"],
        "catalogue_id": nominations["catalogue_id"],
        "selected_order": selected_order,
        "nomination_root": key("selected-nomination-root", selected_order),
        "templates": deepcopy(templates_by_family),
        "template_assignment_root": template_assignment["root"],
        "public_variant_root": public_variant_root,
        "packages": packages,
    }
    commitment = {
        "enrollment_id": body["enrollment_id"],
        "catalogue_id": body["catalogue_id"],
        "selected_order": selected_order,
        "nomination_root": body["nomination_root"],
        "templates": body["templates"],
        "template_assignment_root": body["template_assignment_root"],
        "public_variant_root": public_variant_root,
        "candidate_ids": packages["candidate_ids"],
        "package_root": packages["root"],
    }
    return body | {"generation_root": key("task-generation", commitment)}


def verify_task_generation(generation, nominations, verify_rater, templates_by_family=None):
    """Rebuild packages from the nomination result supplied by the caller.

    The caller must provide the exact output of the authenticated family
    nomination adapter. This function verifies deterministic package replay;
    it does not authenticate source snapshots on its own.
    """
    require(
        type(generation) is dict
        and set(generation)
        == {
            "enrollment_id",
            "catalogue_id",
            "selected_order",
            "nomination_root",
            "templates",
            "template_assignment_root",
            "public_variant_root",
            "packages",
            "generation_root",
        },
        "invalid task generation record",
    )
    if templates_by_family is None:
        templates_by_family = generation["templates"]
    need(
        templates_by_family == generation["templates"],
        "task template registry differs from generation",
    )
    need(
        generation
        == generate_task_packages(
            nominations,
            _manifests_from_generation(generation),
            verify_rater,
            templates_by_family,
        ),
        "task generation does not replay",
    )
    return generation


def _manifests_from_generation(generation):
    """Recover complete public classifier evidence for deterministic replay."""
    require(type(generation["packages"]) is dict, "invalid generated package set")
    output = {}
    for package in generation["packages"].get("packages", []):
        require(type(package) is dict, "invalid generated task package")
        evidence = package.get("complexity_evidence")
        require(type(evidence) is dict, "generated complexity evidence missing")
        output[package.get("candidate_id")] = {
            "task_contract": package.get("task_contract"),
            **evidence,
            "acceptance_checks": package.get("acceptance_checks"),
            "attestations": package.get("policy", {}).get("attestations"),
        }
    return output
