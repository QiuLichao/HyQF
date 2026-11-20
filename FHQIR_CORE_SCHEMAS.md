# FHQIR 1.0 Core Schemas

Status: Normative design specification

Version: 1.0

Companion documents: `FHQIR_DESIGN.md`, `FHQIR_TEXT_FORMAT.md`

This document is the declarative schema catalog for the FHQIR 1.0 core. It
fixes operation shapes, type constraints, effects, resource transfer, region
contracts, validation order, and verifier extraction boundaries. An
implementation may encode the tables as Python data, generated code, or another
closed representation, but behavior must match this specification.

## 1. Schema Notation

The tables use these metavariables:

```text
C       any classical scalar: Bool, Bit, Int, UInt, Float, or Complex
K       any non-linear core-valid type composed from classical values
N       Int or UInt
R       Int, UInt, or Float
S       Int, UInt, Float, or Complex
T       any core-valid type
L       any linear type
A<T,n>  Array<T,n>
Tup<T*> Tuple<T...>
P*      zero or more classical parameter types
Q*      one or more quantum-leaf-containing types
```

`same(i)` means the same structural type as operand `i`. `callee.params` and
`callee.results` are obtained from a resolved declaration, never from a name
heuristic. Variadic segments have an explicit count attribute or are determined
unambiguously from the referenced signature.

Each schema specifies:

```text
operands, results, required attributes, regions, effects, resource flow, traits
```

Unknown attributes are rejected unless the schema contains an explicit
`extensions` dictionary. Missing attributes, extra regions, and ambiguous
variadic partitions are errors.

## 2. Core Dialect Manifest

FHQIR 1.0 fixes these dialect versions:

| Dialect | Version | Status |
|---|---:|---|
| `fhq` | 1.0 | core |
| `builtin` | 1.0 | core |
| `arith` | 1.0 | core |
| `logic` | 1.0 | core |
| `bit` | 1.0 | core |
| `cast` | 1.0 | core |
| `complex` | 1.0 | core |
| `aggregate` | 1.0 | core |
| `array` | 1.0 | core |
| `quantum` | 1.0 | core |
| `func` | 1.0 | core |
| `scf` | 1.0 | core |
| `cf` | 1.0 | core |
| `functional` | 1.0 | reserved, parse-only in the core milestone |

The manifest is immutable. Adding an optional attribute is a dialect minor
change; changing an existing type rule, effect, transfer, or denotation is a
major change.

## 3. Common Rules

### 3.1 Effects

The normalized effect set is one of:

```text
[pure]
any nonempty subset of [allocation, measurement, terminal, control, unitary]
```

`pure` is the identity summary and never coexists with another effect. An
ordinary operation obtains effects from its schema and resolved callee. A
region operation adds the union of nested reachable effects. A defined
function's declared set must exactly equal the fixed-point transitive summary.

`terminal` means at least one quantum input lineage ends without a successor.
It is derived from complete resource flow when lowering the current frontend,
whose source-level `Effect` enum does not yet expose that member. A declaration
with any terminal input MUST include it, and one without terminal flow MUST NOT.

`unitary` says the quantum denotation is unitary; it does not mean the operation
has no classical parameter computation. `control` denotes classical runtime
control. Coherent quantum control remains unitary and does not add the
classical `control` effect. Terminal quantum consumption is detected by
resource flow and is intentionally not disguised as `pure` for verifier
eligibility.

### 3.2 Values and linearity

Every operand is a use and every result is a definition. Classical uses are
non-consuming. Every use of a linear operand consumes its SSA owner. A result
whose type is linear starts `Available`. Structured region transfer is governed
by Section 12.

No operation may return a linear result without a complete resource origin.
No operation may attach a resource origin to a classical result.

### 3.3 ABI paths

Function and operation signatures are ordered lists of types. Quantum paths
always start with the argument or result list index:

```text
qpaths(types):
  for root_index, T in enumerate(types):
    flatten(T, [root_index])

flatten(Qubit or Qumode, p)       = [p]
flatten(Tuple<T0...Tk>, p)        = concat(flatten(Ti, p + [i]))
flatten(Array<T,N>, p)            = concat(flatten(T, p + [i])) for i=0..N-1
flatten(classical, p)             = []
```

`Qudit` and dynamic quantum arrays have no core-valid path expansion. Source
tuple return shapes are converted to the flat IR result list by `TypeLayout`;
an intentionally first-class tuple remains one `Tuple` result and therefore
has a nested path.

### 3.4 Exact classical semantics

Core classical operations are total only under their declared preconditions.
Division by zero, invalid casts, negative integer powers requiring a fractional
result, and violated symbolic-domain requirements are not runtime poison in
1.0: the frontend/lowerer must prove or materialize an assumption accepted by
the verifier. Otherwise lowering reports `LoweringUnsupported`.

Integer arithmetic is mathematical unbounded integer arithmetic. `UInt` is a
mathematical non-negative integer, not machine-width arithmetic. No overflow
exists in core FHQIR. A future backend must introduce target-width casts in a
backend dialect.

## 4. Declaration Schemas

All top-level declaration names are unique across declaration kinds in one
module. A public name is linkage identity. A private name may be alpha-renamed
only by a transformation that updates every reference and preserves the
declaration's version and kind.

### 4.1 `fhq.symbol`

- Type: one of `Bool`, `Bit`, `Int`, `UInt`, `Float`, `Complex`.
- Optional region: zero arguments; one `Bool` `fhq.constraint_yield`.
- Allowed operations: pure classical operations and `symbol.ref` only.
- Constraints across the module form an acyclic dependency graph.
- Effect: `pure`.

### 4.2 `fhq.qop`

- Name, semantic version, signature, normalized effects, and complete resource
  flow are mandatory.
- The signature contains at least one quantum input or output leaf; a
  classical-only callable is a function, not a qop.
- Its normalized effects contain at least one of `unitary`, `measurement`,
  `allocation`, or `terminal`. A quantum state transformation cannot use
  `[pure]` as an unspecified catch-all; an unclassified source qop receives a
  lowering diagnostic.
- `semantics` is optional for validation but mandatory for verifier extraction.
- A unitary qop has a bijection over equal-kind input/output quantum leaves,
  no fresh or terminal leaves, and no `allocation` or `measurement` effect.
- Fresh flow requires `allocation`; terminal flow requires `terminal`.
- A `conversion` ID is mandatory for each successor edge whose resource leaf
  type differs. One declaration-level ID covers all such edges in 1.0.
- Duplicate names at the same qualified name/version are invalid.

### 4.3 `fhq.extern`

- Same signature, effect, and flow completeness rules as qops.
- It represents a function call boundary, not a primitive qop.
- Host trust, implementation, and semantic summary are external registry facts.

### 4.4 `fhq.func`

- Body contains exactly one entry block.
- Entry block argument values are the declaration parameters.
- Every reachable function exit is a `func.return` with exact result layout.
- Recursive strongly connected components containing a linear parameter or
  result are invalid in core 1.0.
- Resource and effect summaries are recomputed, compared with serialized
  declarations where present, and stored on the frozen analysis view.

## 5. Builtin and Symbol Operations

| Opcode | Operands | Results | Required attributes | Effects |
|---|---|---|---|---|
| `builtin.constant` | `()` | `(C)` | `value` | `pure` |
| `symbol.ref` | `()` | `(C)` | `symbol` | `pure` |
| `fhq.constraint_yield` | `(Bool)` | `()` | none | `pure` |

`builtin.constant.value` must match its result type:

| Result | Allowed value |
|---|---|
| `Bool` | BoolAttr |
| `Bit` | `integer<0>` or `integer<1>` |
| `Int` | IntegerAttr |
| `UInt` | non-negative IntegerAttr |
| `Float` | DecimalAttr or RationalAttr |
| `Complex` | ComplexAttr, or exact real promoted with zero imaginary part |

`symbol.ref.symbol` resolves to an `fhq.symbol` of exactly the result type.
`fhq.constraint_yield` is legal only as the terminator of a symbol constraint.

## 6. Arithmetic, Logic, and Cast Operations

### 6.1 Arithmetic

| Opcode | Operands | Results | Additional rule |
|---|---|---|---|
| `arith.add` | `(S,S)` | `(same(0))` | operand types equal |
| `arith.sub` | `(S,S)` | `(same(0))` | operand types equal |
| `arith.mul` | `(S,S)` | `(same(0))` | operand types equal |
| `arith.div` | `(Float,Float)` or `(Complex,Complex)` | `(same(0))` | divisor nonzero |
| `arith.mod` | `(N,N)` | `(same(0))` | divisor nonzero |
| `arith.pow` | `(S,Int)` | `(same(0))` | exact integer exponent |
| `arith.neg` | `(Int)`, `(Float)`, or `(Complex)` | `(same(0))` | exact negation |
| `arith.eq` | `(K,K)` | `(Bool)` | operand types equal; structural on aggregates |
| `arith.ne` | `(K,K)` | `(Bool)` | operand types equal; structural on aggregates |
| `arith.lt` | `(R,R)` | `(Bool)` | operand types equal |
| `arith.le` | `(R,R)` | `(Bool)` | operand types equal |
| `arith.gt` | `(R,R)` | `(Bool)` | operand types equal |
| `arith.ge` | `(R,R)` | `(Bool)` | operand types equal |

All are `pure` and regionless. Mixed numeric source expressions are lowered by
explicit casts before these operations. Integer source division is cast to
`Float`. Source `%` on `Float` or `Complex`, and non-integer exponentiation that
cannot be represented by another registered exact operation, are intentional
frontend-to-IR boundary diagnostics in 1.0. The frontend type checker must be
tightened to reject those forms before D2 is declared complete.

Integer modulo uses Euclidean semantics: for nonzero `b`, `a = b*q + r`,
`0 <= r < abs(b)`. Integer powers with a negative exponent require a prior cast
to `Float` or `Complex` and lower to verifier-supported exact expression nodes
only when their domain preconditions are established.

### 6.2 Logic and bit operations

| Opcode | Operands | Results |
|---|---|---|
| `logic.and` | `(Bool,Bool)` | `(Bool)` |
| `logic.or` | `(Bool,Bool)` | `(Bool)` |
| `logic.not` | `(Bool)` | `(Bool)` |
| `bit.and` | `(Bit,Bit)` or `(Int,Int)` | `(same(0))` |
| `bit.or` | `(Bit,Bit)` or `(Int,Int)` | `(same(0))` |
| `bit.xor` | `(Bit,Bit)` or `(Int,Int)` | `(same(0))` |

These operations are `pure`. Integer bit operations use infinite two's-
complement semantics. A backend targeting fixed-width integers must make width
and truncation explicit outside the core.

### 6.3 Casts and complex operations

| Opcode | Operands | Results | Rule |
|---|---|---|---|
| `cast.bool` | `(Bit)` | `(Bool)` | `0 -> false`, `1 -> true` |
| `cast.int` | `(Bit)` or `(UInt)` | `(Int)` | exact |
| `cast.uint` | `(Bit)` or non-negative `(Int)` | `(UInt)` | proof required for Int |
| `cast.float` | `(Bit)` or `(Int)` or `(UInt)` | `(Float)` | exact |
| `cast.complex` | `(Bit)` or `(Int)` or `(UInt)` or `(Float)` | `(Complex)` | zero imaginary part |
| `complex.conjugate` | `(Complex)` | `(Complex)` | exact |

All are `pure`. FHQIR 1.0 has no implicit casts.

## 7. Aggregate and Array Operations

### 7.1 Tuples

| Opcode | Operands | Results | Resource flow |
|---|---|---|---|
| `aggregate.pack_tuple` | `(T0...Tn)` | `(Tuple<T0...Tn>)` | leaf-wise positional successor |
| `aggregate.unpack_tuple` | `(Tuple<T0...Tn>)` | `(T0...Tn)` | inverse leaf-wise successor |

Both are `pure` for effect accounting and linear when any leaf is linear. Pack
consumes linear operands; unpack consumes a linear aggregate. Empty tuple pack
is allowed and produces the non-linear `Tuple<>` value.

### 7.2 Classical arrays

| Opcode | Operands | Results | Attributes | Rule |
|---|---|---|---|---|
| `array.create` | `N` operands of `K` | `(Array<K,N>)` | none | operand/result element types agree |
| `array.get` | `(Array<K,n>, Int)` | `(K)` | none | `0 <= index < length` proved |
| `array.set` | `(Array<K,n>, Int, K)` | `(Array<K,n>)` | none | immutable update; bounds proved |
| `array.length` | `(Array<K,n>)` | `(Int)` | none | exact non-negative extent |

These forms reject a quantum-containing element type. `n` may be static,
symbolic, or dynamic. Array values are immutable classical SSA values, so old
versions may be reused. `array.create` is the lowering target for a classical
array literal; its result extent is the operand count. A dynamic index without
a proved bounds condition receives a documented lowering-boundary diagnostic
in core 1.0 rather than inheriting host-language indexing behavior.

### 7.3 Static quantum arrays

| Opcode | Operands | Results | Resource flow |
|---|---|---|---|
| `array.unpack` | `(Array<T,N>)` | `N` results of `T` | array leaf `[0][i]...` to result `[i]...` |
| `array.pack` | `N` operands of `T` | `(Array<T,N>)` | operand `[i]...` to result `[0][i]...` |

Here `N` is a compile-time positive integer and `T` contains at least one
quantum leaf. Zero-length quantum arrays are invalid because they would be
classified as linear while owning no resource leaf. Unpack/pack are `pure` for effect accounting but
are consuming linear operations.

Between one `array.unpack` and the restoring `array.pack`, all element versions
must remain in the same straight-line block. No element may cross a call,
return, region edge, second unpack, or unrelated pack. Each original position
must contribute exactly one successor or a schema-authorized fresh replacement;
terminal removal without a matching array type change is invalid.

## 8. Quantum Operations

### 8.1 Allocation

| Opcode | Operands | Results | Attributes | Flow | Effects |
|---|---|---|---|---|---|
| `quantum.alloc_qubit` | `()` | `(Qubit)` | optional `allocation_class` | fresh result | `allocation` |
| `quantum.alloc_qumode` | `()` | `(Qumode)` | optional `allocation_class` | fresh result | `allocation` |
| `quantum.alloc_array` | `()` | `(Array<Q,N>)` | `element`, `extent`, optional `allocation_class` | every leaf fresh | `allocation` |

`Q` is `Qubit` or `Qumode`; `N` is a compile-time positive integer and
must agree with the result type. Default allocation classes are `"qubit"`,
`"qumode"`, and the element class respectively.

### 8.2 Qop application

```text
quantum.apply(callee.params) -> (callee.results)
required attribute: callee = SymbolRefAttr to fhq.qop
regions: 0
effects: callee.effects
resource flow: callee.flow instantiated on operands/results
```

The callee must not have the `measurement` effect; measurement qops use
`quantum.measure`. Allocation and terminal flow are allowed only when declared.
Result ordering is exactly the declaration order. The parser never infers a
callee from result or operand types.

### 8.3 Measurement

```text
quantum.measure(callee.params) -> (callee.results)
required attribute: callee = SymbolRefAttr to fhq.qop
regions: 0
effects: callee.effects, including measurement
resource flow: callee.flow
```

The callee must include `measurement`. A non-destructive measurement declares a
successor for every measured resource; a destructive measurement marks it
terminal. Classical result ordering is part of the ABI.

### 8.4 Coherent control

```text
quantum.controlled_apply(controls..., callee.params...)
  -> (control_successors..., callee.results...)

attributes:
  callee          SymbolRefAttr to a unitary fhq.qop
  control_count   IntegerAttr k, k >= 1
  control_values  ArrayAttr of k IntegerAttr values, each 0 or 1
regions: 0
effects: unitary
```

Every control operand/result is `Qubit`. The callee must be unitary, bijective,
non-allocating, non-measuring, and non-terminal. Classical callee parameters
remain after the controls in their declared positions. Base quantum operands
are targets, even when the qop itself is hybrid. Flow is:

```text
result[i] = successor(argument[i])                         for 0 <= i < k
result[k + r] = shifted(callee.flow.result[r], by k)      for base results
```

`shifted` adds `k` to the root argument/result index where appropriate. The
selected control bit pattern is semantic and ordered. Duplicate control SSA
values, overlap between a control and a base quantum operand, or duplicate base
operands are rejected by ordinary linear ownership.

### 8.5 Explicit terminal consumption

```text
quantum.discard(L) -> ()
attributes: optional reason = StringAttr
effects: terminal
resource flow: every input leaf terminal
```

`quantum.discard` is a trusted core terminal consumer. It is valid IR but makes
the containing function ineligible for unitary equivalence. A qop with terminal
flow may alternatively be represented by `quantum.apply`; its semantic ID then
defines any additional physical meaning.

## 9. Function Operations

### 9.1 Calls

```text
func.call(callee.params) -> (callee.results)
required attribute: callee = SymbolRefAttr to fhq.func or fhq.extern
regions: 0
effects: transitive callee effects
resource flow: computed or declared callee summary
```

The exact declaration version and qualified symbol are part of linkage. A
defined callee with an incomplete resource summary cannot be called with linear
values in core 1.0. Calls in a recursive linear SCC are invalid.

### 9.2 Return

```text
func.return(function.results) -> ()
attributes: none
regions: 0
traits: Terminator
```

It is legal only in a function body or a nested structured region belonging to
that function. Its operands exactly match the containing function's result
list. Every live linear value on that path is among the returned operands or
has already been terminally consumed.

## 10. Structured Control

### 10.1 `scf.if`

```text
scf.if(Bool, carried...) -> (joined...)
regions: exactly 2, then followed by else
region arguments: exactly carried types, in order
allowed terminators: scf.yield, func.return
attributes: none in core 1.0
effects: control union nested reachable effects
traits: RegionBranch
```

Every `scf.yield` carries exactly the operation result types. A branch ending in
`func.return` has no edge to the parent continuation. Every path in a region
ends in one allowed terminator. An `if` with no source else still has an
explicit pass-through else region.

All values used in either region but defined outside it must be explicit
carried operands, including classical values. This requirement is stricter than
linear ownership alone and makes region dependency and hashing local.

If either region may exit through `func.return`, every linear value available
before the `scf.if` must be carried, even when that branch only passes it to the
return. This lets the nested exit account for all live ownership. If both
regions always return, `scf.if` has zero results and is followed by a proven
`cf.unreachable` terminator in the parent block; no ordinary continuation is
valid.

Transfer for each branch is:

```text
consume each linear carried operand once at the parent scf.if
create corresponding Available branch arguments independently per branch
validate each mutually exclusive branch from that state
consume yielded linear values at scf.yield
create Available parent results for each path that reaches continuation
```

The independent region arguments are path alternatives, not cloned quantum
states. Their lineage joins into one parent result position. If one branch
returns and the other yields, the result exists only on continuation paths and
dominates all reachable continuation uses.

### 10.2 `scf.yield`

```text
scf.yield(parent_if.results) -> ()
traits: Terminator
```

It is legal only in an `scf.if` region in core 1.0. It transfers ownership to
the matching parent result positions.

### 10.3 `cf.unreachable`

```text
cf.unreachable() -> ()
traits: Terminator
```

It is accepted only when a prior structural analysis proves the block entry
unreachable. Since all core regions are single-block and entered by their
parent, ordinary lowered source does not emit it. It exists for checked rewrite
results, not as a way to suppress resource leaks.

### 10.4 Reserved control operations

`scf.while`, `scf.for`, `scf.condition`, `scf.continue`, and `scf.break` are
reserved but are not in the core 1.0 manifest. A parser may retain them through
an optional newer dialect; the 1.0 validator reports `IR_UNKNOWN_SCHEMA`.

## 11. Functional Operations

`functional.adjoint`, `functional.controlled`, `functional.compose`, and
`functional.repeat` are reserved for Phase F. Their names and intended object
model do not make them legal core operations. Phase F must publish a
`functional` dialect minor/major specification covering function-value types,
capture rules, effects, resource summaries, and verifier extraction before they
can pass validation.

This boundary prevents a parser-visible placeholder from being mistaken for a
semantically complete transform.

## 12. Ownership Validation Algorithm

Ownership validation runs after structure, schema, type, SSA, and dominance
validation. It never relies on source variable names.

```text
validate_region(region, entry_state):
  state = copy(entry_state)
  for op in block.operations:
    require every operand is defined and dominates op

    if op is scf.if:
      require state[v] == Available for each linear carried operand v
      mark each such v = Consumed(op)
      then_state = state for classical values plus fresh Available then args
      else_state = state for classical values plus fresh Available else args
      then_exit = validate_region(then, then_state)
      else_exit = validate_region(else, else_state)
      check_region_exit_layouts(then_exit, else_exit, op.results)
      mark each linear op result Available on continuation paths
      continue

    for each linear operand v:
      require state[v] == Available
      state[v] = Consumed(op)

    instantiate op.resource_flow
    require all quantum output leaves have one legal origin
    mark each linear result Available

    if op is terminator:
      require no Available linear value remains except transferred operands
      return typed exit descriptor

  error IR_MISSING_TERMINATOR
```

For ordinary operations, consuming an aggregate consumes all its quantum leaves
as one SSA owner; leaf resource paths prove lineage and bijection but do not
create borrowable aliases. Static `array.unpack` is the only core operation that
turns one array owner into independent element owners.

The validator records, for each linear result leaf, exactly one of:

```text
Successor(input leaf)
Fresh(allocation class)
BranchJoin(then leaf, else leaf)
```

Terminal input leaves are recorded at their consuming operation. A branch join
is valid only when both continuing alternatives produce the same type and
resource kind; their historical lineage roots need not be the same when both
branches are explicitly allowed allocations, but such a join is not unitary-
verifier eligible.

## 13. Validation Pipeline

Validation order is fixed so later layers may rely on earlier facts:

```text
1. text/object structural integrity
2. module version and dialect requirements
3. declaration uniqueness and symbol resolution
4. schema resolution and operation arity
5. type and attribute constraints
6. region ownership and terminator context
7. SSA definition, use, dominance, and isolation
8. linear ownership and aggregate completeness
9. resource-flow completeness and kind conversion
10. call graph, recursion boundary, and function summaries
11. effect fixed point and declaration agreement
12. source-map consistency
13. verifier-profile eligibility (analysis, not core validity)
```

Layers 1-12 produce core validity. Layer 13 produces an eligibility result and
never changes validity.

Diagnostics are sorted by `(file, start offset, layer, operation traversal
index, code)`. Object-only modules without locations use declaration and
operation traversal order.

## 14. Required Diagnostic Codes

A conforming validator uses stable codes at least at this granularity:

```text
IR_BAD_VERSION              IR_UNKNOWN_DIALECT
IR_DUPLICATE_SYMBOL         IR_UNRESOLVED_SYMBOL
IR_LINKAGE_CONFLICT         IR_CONSTRAINT_CYCLE
IR_UNKNOWN_SCHEMA           IR_BAD_ARITY
IR_MISSING_ATTRIBUTE        IR_UNKNOWN_ATTRIBUTE
IR_ATTRIBUTE_TYPE           IR_TYPE_MISMATCH
IR_INVALID_REGION_COUNT     IR_INVALID_TERMINATOR
IR_MISSING_TERMINATOR       IR_DUPLICATE_DEFINITION
IR_USE_BEFORE_DEFINITION    IR_DOMINANCE
IR_ILLEGAL_CAPTURE          IR_REGION_ESCAPE
IR_LINEAR_DOUBLE_USE        IR_LINEAR_LEAK
IR_LINEAR_JOIN_MISMATCH     IR_RESOURCE_PATH
IR_RESOURCE_DUPLICATE       IR_RESOURCE_MISSING_ORIGIN
IR_RESOURCE_UNAUTHORIZED_FRESH
IR_RESOURCE_KIND_CONVERSION IR_ARRAY_INCOMPLETE
IR_CALL_SUMMARY_INCOMPLETE  IR_RECURSIVE_LINEAR_CALL
IR_EFFECT_MISMATCH
IR_LIMIT_EXCEEDED
```

Diagnostics may add more specific subcodes. They must identify the primary
operation/declaration and related definition, first consumer, contract clause,
or branch edge where applicable.

## 15. Symbolic Extraction Contract

Extraction consumes only a validated, frozen function plus a validated
`VerificationQuery`. It first checks:

```text
- identical paired input/output ABI leaf types
- complete bijective resource summaries
- no Fresh or terminal flow
- no allocation, measurement, or terminal effect
- no unsupported recursion or operation schema
- all qops have trusted semantic providers with matching signatures,
  resource flow, convention IDs, and provider content hashes
```

The extractor walks operation order while maintaining:

```text
ValueId -> exact SymbolicExpr for classical values
quantum resource leaf -> SymbolicWire
ordered OperatorExpr accumulator
classical predicate -> bounded Conditional decision node
classical result position -> exact SymbolicExpr
```

Core extraction mapping is:

| FHQIR construct | Extracted form |
|---|---|
| exact constants/symbols/arithmetic | exact expression DAG |
| unitary `quantum.apply` | registered primitive/operator node |
| `quantum.controlled_apply` | `Controlled` with exact pattern |
| tuple/static-array pack/unpack | wire-layout permutation only |
| eligible `func.call` | inlined body or checked semantic summary |
| symbolic classical `scf.if` | bounded `Conditional` case split |
| `func.return` | ordered output-wire projection/permutation plus classical expression roots |

Measurement, allocation, discard, terminal qops, unknown semantics, opaque
extensions, dynamic quantum arrays, loops, and recursive quantum calls produce
a stable `UnknownReason`; they never cause best-effort operator extraction.

### 15.1 Exact equivalence

`Exact` compares the full denotation including accumulated scalar phase,
control-relative phase, wire permutation, and every satisfiable symbolic
condition leaf.

### 15.2 Global-phase equivalence

`GlobalPhase` may remove one scalar phase only from the root denotation after
all compose, tensor, controlled, conditional, and permutation nodes are built.
No phase may be removed within a controlled target or a conditional branch.

### 15.3 Result discipline

`Equivalent` requires a replayable trusted certificate. `NotEquivalent`
requires an exact witness or a differing invariant from a complete domain.
Failure to normalize, missing rules, undecidable assumptions, and exhausted
budgets are `Unknown`, not non-equivalence.

## 16. Standard Qop Contracts

The standard declarations use these exact signatures and positional flows:

| Symbol | Signature | Semantic ID |
|---|---|---|
| `@std::H` | `(Qubit) -> (Qubit)` | `hyqf.std.h.v1` |
| `@std::X` | `(Qubit) -> (Qubit)` | `hyqf.std.x.v1` |
| `@std::RZ` | `(Float,Qubit) -> (Qubit)` | `hyqf.std.rz.v1` |
| `@std::CX` | `(Qubit,Qubit) -> (Qubit,Qubit)` | `hyqf.std.cx.v1` |
| `@std::D` | `(Complex,Qumode) -> (Qumode)` | `hyqf.std.d.v1` |
| `@std::R` | `(Float,Qumode) -> (Qumode)` | `hyqf.std.r.v1` |
| `@std::S` | `(Complex,Qumode) -> (Qumode)` | `hyqf.std.s.v1` |
| `@std::BS` | `(Float,Float,Qumode,Qumode) -> (Qumode,Qumode)` | `hyqf.std.bs.v1` |
| `@std::CD` | `(Complex,Qubit,Qumode) -> (Qubit,Qumode)` | `hyqf.std.cd.v1` |
| `@std::CR` | `(Float,Qubit,Qumode) -> (Qubit,Qumode)` | `hyqf.std.cr.v1` |
| `@std::JC` | `(Float,Float,Qubit,Qumode) -> (Qubit,Qumode)` | `hyqf.std.jc.v1` |
| `@std::measure_z` | `(Qubit) -> (Qubit,Bit)` | `hyqf.std.measure_z.v1` |
| `@std::measure_n` | `(Qumode) -> (Qumode,UInt)` | `hyqf.std.measure_n.v1` |
| `@std::measure_x` | `(Qumode) -> (Qumode,Float)` | `hyqf.std.measure_x.v1` |

All unitary rows map quantum inputs to outputs in encounter order. Measurement
rows map the input resource to result `[0]` and produce a classical result
`[1]`. Their symbolic eligibility and mathematical definitions are fixed in
Section 24 of `FHQIR_DESIGN.md`.

The current frontend registry spelling `std::Name` maps directly to these
symbols. User source qops map to `@source::Name` and, in HyQF 0.1, use the
explicit positional flow policy. A host qop with non-positional flow must supply
the complete declaration shown in `FHQIR_TEXT_FORMAT.md`.

## 17. Conformance Matrix

Every schema receives tests in four independent dimensions:

```text
parse/print     canonical text and round trip
readable        concise snapshot with visible effects/resource transfer
validate        positive and one-fault negative object/text fixtures
ownership       each linear input/output/branch/aggregate edge
extract         expected operator node or exact UnknownReason
```

At minimum, mutation tests independently alter operand arity, result arity,
type, attribute kind, region count, terminator, resource predecessor, effect,
callee version, result order, control pattern, and source location. Only source
location mutation may leave both semantic equality and `BodyHash` unchanged.

The FHQIR 1.0 design is considered closed when every core opcode in this file
has all four test dimensions, every reserved opcode is rejected by core
validation, and no parser or validator behavior depends on an unversioned host
callback.
