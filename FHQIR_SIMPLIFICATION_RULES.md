# FHQIR Initial Simplification Rules

Status: Normative MVP design; implementation pending

Target: FHQIR 1.0

This document defines the first semantics-preserving FHQIR simplifier and the
trusted local rules shared with the symbolic verifier. `FHQIR_DESIGN.md` and
`FHQIR_CORE_SCHEMAS.md` remain authoritative for IR and gate semantics.

## 1. Scope

The MVP simplifies validated FHQIR without changing:

- types, SSA dominance, effects, or structured control flow;
- linear ownership and quantum resource flow;
- result order, wire permutation, or classical results;
- exact scalar phase.

It does not perform hardware optimization, approximate synthesis, arbitrary
commutation, gate decomposition, loop optimization, or measurement/control-flow
rewriting.

## 2. Equivalence Policy

### 2.1 Compiler mode

The compiler uses exact equivalence only:

```text
[[before]] = [[after]]
```

All compiler rules in this document are marked `EXACT`.

### 2.2 Global-phase mode

The verifier may compare complete functions modulo one root global phase:

```text
[[f]] = exp(i * phi) [[g]]
```

Phase MUST NOT be discarded inside a controlled operation, conditional branch,
tensor component, or callable body. It may be removed only from the completed
root denotation.

For the FHQIR convention

```text
RZ(theta) = diag(exp(-i*theta/2), exp(i*theta/2))
```

```text
RZ(0)    = I       exact
RZ(2*pi) = -I      global phase only
RZ(4*pi) = I       exact
```

The MVP implements only `RZ(0) -> I`; periodic reduction is deferred.

## 3. Rule Eligibility

Input MUST be a validated, frozen module. Every quantum rewrite MUST prove:

1. Expected operation schema and version.
2. Trusted `symbolic_semantics_id` and convention ID.
3. Exact operand/result types and permitted effects.
4. Complete, bijective resource flow.
5. Identical ordered logical resource support where required.
6. No intervening operation touches that support.
7. All symbolic side conditions under the active assumptions.
8. Valid dominance and single-use ownership after substitution.

Rules match semantic IDs, not source names. `@source::X` is not standard `X`
unless a trusted registry entry explicitly gives it that semantics.

### 3.1 Logical adjacency

Adjacency follows resource lineage, not textual position. Disjoint operations
may occur between a cancellable pair:

```text
X(q0); H(q1); X(q0)  -> H(q1)
```

Cancellation is forbidden if an intervening operation touches any matched
wire.

### 3.2 Rewrite barriers

The MVP never matches across:

- block or region boundaries;
- `scf.if`, loops, or region-owning operations;
- measurement, allocation, or terminal consumption;
- opaque operations or incomplete resource contracts;
- calls not already checked and inlined;
- declared source/backend barriers.

## 4. Exact Expression Normalization

Parameters use exact typed expression DAGs. Decimal literals are exact decimal
rationals; no floating-point epsilon is allowed.

Enabled scalar rules:

```text
a + 0 -> a       0 + a -> a       a - 0 -> a
a - a -> 0       a + (-a) -> 0    -(-a) -> a
a * 1 -> a       1 * a -> a       a / 1 -> a
constant op constant -> exact constant, when defined
```

Commutative operands use deterministic structural order. Associative addition
and multiplication are flattened only within the same exact type.

Every matched expression must be well-defined under the assumptions. For
example, `(1/x) - (1/x) -> 0` requires proof that `x != 0`.

A side-condition query returns `ProvedTrue`, `ProvedFalse`, or `Unknown`. A
rewrite runs only for `ProvedTrue`; `Unknown` is never guessed.

## 5. Quantum Rules

`I` below means removal of the matched operations and ordered rewiring of final
results to initial operands. No explicit identity qop is emitted.

### 5.1 DV rules

| Rule ID | Pattern | Replacement | Conditions |
|---|---|---|---|
| `fhqir.dv.h_cancel.v1` | `H(q); H(q)` | `I(q)` | Same lineage; `hyqf.std.h.v1` |
| `fhqir.dv.x_cancel.v1` | `X(q); X(q)` | `I(q)` | Same lineage; `hyqf.std.x.v1` |
| `fhqir.dv.cx_cancel.v1` | `CX(c,t); CX(c,t)` | `I(c,t)` | Same ordered control/target |
| `fhqir.dv.rz_fuse.v1` | `RZ(a,q); RZ(b,q)` | `RZ(a+b,q)` | Same lineage |
| `fhqir.dv.rz_zero.v1` | `RZ(a,q)` | `I(q)` | Prove `a = 0` |

`RZ(a); RZ(-a) -> I` follows from fusion and zero elimination.

`CX(c,t); CX(t,c)` MUST NOT cancel: control and target order is semantic.

### 5.2 Controlled involutions

Rule `fhqir.controlled.involution_cancel.v1`:

```text
controlled[p](U, controls, targets);
controlled[p](U, controls, targets)
  -> I(controls, targets)
```

The base operation must be registry-certified as an exact involution. Base
semantic ID, parameters, ordered controls, control values, ordered targets, and
convention ID must all match.

### 5.3 Adjoint pairs

Rule `fhqir.unitary.adjoint_pair_cancel.v1`:

```text
U[p](w); U_dagger[adjoint_params(p)](w) -> I(w)
U_dagger[adjoint_params(p)](w); U[p](w) -> I(w)
```

The trusted semantic registry must provide and check the adjoint relation.

### 5.4 CV and hybrid rules

| Rule ID | Pattern | Replacement | Conditions |
|---|---|---|---|
| `fhqir.cv.r_zero.v1` | `R(a,m)` | `I(m)` | Prove `a = 0` |
| `fhqir.cv.r_fuse.v1` | `R(a,m); R(b,m)` | `R(a+b,m)` | Same mode lineage |
| `fhqir.cv.d_zero.v1` | `D(a,m)` | `I(m)` | Prove complex `a = 0` |
| `fhqir.cv.s_zero.v1` | `S(z,m)` | `I(m)` | Prove complex `z = 0` |
| `fhqir.cv.bs_zero.v1` | `BS(a,p,m0,m1)` | `I(m0,m1)` | Prove `a = 0`; same ordered modes |
| `fhqir.hybrid.cd_zero.v1` | `CD(a,q,m)` | `I(q,m)` | Prove `a = 0` |
| `fhqir.hybrid.cr_zero.v1` | `CR(a,q,m)` | `I(q,m)` | Prove `a = 0` |
| `fhqir.hybrid.jc_zero.v1` | `JC(a,p,q,m)` | `I(q,m)` | Prove `a = 0` |

All require the corresponding standard semantic ID and exact unitary effects.

Generic displacement fusion is deferred because

```text
D(alpha)D(beta)
  = exp(i * Im(alpha * conjugate(beta))) D(alpha + beta)
```

The phase cannot be dropped. A later symbolic normalizer may fuse these gates
while retaining the phase explicitly.

Also deferred: nonzero squeezing/beam-splitter composition, phase-sensitive
`CD` fusion, general `CR`/`JC` fusion, and whole-region Gaussian normalization.

## 6. Structural Rules

### 6.1 Aggregate round trips

```text
unpack(pack(v0, ..., vn)) -> (v0, ..., vn)
pack(unpack(v))           -> v
```

The second rule requires the complete aggregate, original canonical path order,
and exact types. It cannot erase a permutation, partial extraction, duplicate
path, or array update.

### 6.2 Identity permutations

A permutation may be removed only when its complete path map is the identity.
Output permutation remains part of function semantics.

### 6.3 Classical dead code

An unused operation may be removed only if all results are classical and its
effect is exactly `{pure}`. Quantum results, measurements, allocations,
terminal operations, unknown calls, and region operations are never DCE.

## 7. Rewrite Execution

Normative order:

```text
1. Validate and freeze input.
2. Normalize exact expressions.
3. Remove aggregate round trips.
4. Build use-def and resource-lineage analyses.
5. Visit functions and operations in canonical order.
6. Try rules by priority, then rule ID.
7. Apply one transactional rewrite and requeue affected neighbors.
8. Continue to fixed point or budget limit.
9. Validate and freeze output.
10. Replay the trace when proof evidence is requested.
```

Initial priorities:

```text
10 aggregate identities
20 involution/adjoint cancellation
30 same-generator fusion
40 zero-parameter elimination
90 optional pure classical DCE
```

All gate rules reduce operation count or fuse two operations into one. Rules do
not expand gates. Limits include rewrite steps, expression nodes, proof steps,
and wall time.

For fixed IR, registry, assumptions, and configuration, simplification MUST be
deterministic and idempotent:

```text
simplify(simplify(m)) == semantically_equal(simplify(m))
```

## 8. SSA and Proof Records

For

```text
%q1 = X(%q0)
%q2 = X(%q1)
return %q2
```

the cancellation atomically substitutes `%q2 -> %q0`, removes both operations,
and leaves `return %q0`. Multiwire substitutions preserve result order; for
`CX`, `(c2,t2) -> (c0,t0)` and never the reverse.

Each rule has a stable ID, semantic version, trusted checker ID, priority, and
provider content hash. Each successful step records at least:

```text
rule ID/version
function and matched operation IDs
semantic IDs
ordered value and parameter substitutions
discharged side-condition proof IDs
before/after fragment hashes
```

Failed rewrites are rolled back. Generated values/operations retain source
origin chains. Serialized proof records contain data IDs, not executable code.

## 9. Forbidden Rewrites

```text
X(q); measure_z(q); X(q)       -/-> measure_z(q)
X(q0); X(q1)                   -/-> I
CX(q0,q1); CX(q1,q0)           -/-> I
RZ(0.1); RZ(-0.1000000001)     -/-> I
RZ(2*pi)                       -/-> I in exact mode
@source::X; @source::X         -/-> I without trusted semantics
D(a); D(b)                     -/-> D(a+b) without retained phase
```

Branch-local gates may simplify within a branch, but the MVP does not remove,
merge, hoist, or convert the branch itself. An unused quantum result is an
ownership error, not removable dead code.

## 10. Verifier Integration

Both functions are extracted and simplified with the same registry,
assumptions, and rule versions.

- Equal canonical forms plus successful proof replay may yield `Equivalent`.
- A mismatch after these incomplete rules normally yields `Unknown`.
- `NotEquivalent` requires an exact witness or a differing invariant from a
  complete decision procedure.
- Missing semantics, undecidable conditions, and exhausted budgets produce a
  stable `UnknownReason`.

Thus `X;X` versus identity is directly provable, while an unmatched pair of
circuits is not automatically declared different.

## 11. Required Tests

### Positive

- Every enabled rule and derived `RZ(a);RZ(-a)` cancellation.
- Disjoint intervening operations.
- Correct single- and multiwire SSA rewiring.
- Aggregate identity removal.

### Negative and boundary

- Mismatched gates, resources, control order, polarity, or parameters.
- Intervening use of any matched resource.
- All rewrite barriers.
- Unknown qops with standard-looking names.
- Approximate decimal inequality and unknown symbolic zero.
- `RZ(2*pi)` retention and phase-sensitive displacement cases.

### Invariants

- Output passes all FHQIR validators.
- Types, effects, ABI, classical results, and resource summary are unchanged.
- Linear resources have exactly one legal path.
- Output is deterministic and simplification is idempotent.
- Proof replay succeeds; tampered IDs/substitutions fail closed.
- Long involution and rotation chains remain linear or near-linear.
- Budget exhaustion never creates malformed IR or partial proof.

Small DV exact matrices and exact CV symplectic conventions may serve as
independent test oracles; numerical sampling is never production proof.

## 12. MVP Acceptance

The MVP is complete when:

1. Rule registry, versioning, deterministic scheduler, and budgets exist.
2. Sections 4-6 are implemented transactionally.
3. SSA, origin, use-def, and resource-lineage updates validate independently.
4. Rewrite traces replay in a smaller trusted checker.
5. Section 11 has pytest coverage for every rule and boundary.
6. The verifier reuses rule IDs without importing pass implementation details.
7. Unsupported or undecidable cases remain unchanged or return `Unknown`.

Later versions may add Clifford canonicalization, checked commutation,
phase-carrying Gaussian composition, branch comparison, interprocedural
summaries, bounded exact matrix canonicalization, or proof-producing e-graphs.
