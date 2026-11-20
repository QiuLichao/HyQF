# FHQIR Design Specification

Status: Normative design complete; implementation pending

Target IR version: 1.0

Project: HyQF

Authoritative relationship: this document refines Sections 18, 20, 26, and the Phase D/E/G requirements of `HYQF_DESIGN.md`. If the two documents conflict on FHQIR details, this document takes precedence after the conflict is reviewed and recorded.

Normative companion specifications:

- `FHQIR_TEXT_FORMAT.md` defines lexical syntax, EBNF, canonical printing,
  round trips, extension transport, and hash views.
- `FHQIR_CORE_SCHEMAS.md` defines every core operation/declaration schema,
  validation transfer rule, standard qop contract, and extraction boundary.
- `FHQIR_SIMPLIFICATION_RULES.md` defines the initial trusted local rewrite
  system, phase policy, proof trace, deterministic algorithm, and test matrix.

Together these four documents are the FHQIR 1.0 design. Examples in this
document are explanatory; when an example abbreviates generic syntax, the text
format and schema documents remain normative.

---

## 1. Purpose

FHQIR means **Functional Hybrid Quantum Intermediate Representation**. It is the canonical representation between the validated HyQF frontend and all later analyses, transformations, symbolic verification, serialization, and optional backend adapters.

FHQIR is not a gate-list cache and is not a wrapper around Qiskit, PennyLane, SymPy, NumPy, or a hardware SDK. It is a standalone, backend-neutral, typed, SSA-like IR with first-class linear quantum resources and structured runtime control flow.

Version 1.0 is **verification-first**. Its primary product contract is exact semantic preservation from two validated HyQF functions into a common IR from which an equivalence verifier can either prove a result or return a reasoned `Unknown`. Backend emission, including QIR/LLVM emission, begins only after that verifier contract is implemented and tested; it is not a Phase D-G acceptance requirement. Backend neutrality therefore means that no backend object contaminates the IR, not that every valid 1.0 module is immediately executable on hardware.

The FHQIR core object model can represent a wider program than the 1.0 verifier accepts. The first production-quality implementation must support:

- classical, DV, CV, and hybrid quantum values;
- immutable SSA values and explicit use-def chains;
- linear ownership of every quantum value and quantum aggregate;
- function and qop calls;
- allocation, unitary operations, measurement, and terminal consumption;
- tuples and quantum arrays without implicit copying;
- structured `if` representation and reserved schemas for later loops;
- exact preservation of symbolic parameters;
- deterministic text serialization and round-trip parsing;
- IR validation independent of the source frontend;
- symbolic-verifier extraction without eager matrix expansion;
- verifier profiles for DV, Gaussian CV, and a bounded class of hybrid controlled operations.

---

## 2. Normative Language

The words **MUST**, **MUST NOT**, **SHOULD**, **SHOULD NOT**, and **MAY** are normative.

- A malformed IR object MUST be rejected with an IR diagnostic; core validation MUST NOT rely on Python `assert`.
- A consumer MUST validate an externally loaded module before running transformations, verification, or backend lowering.
- Unsupported semantics MUST produce an explicit unsupported/unknown result, not a guessed interpretation.

---

## 3. Scope and Boundaries

### 3.1 In scope

FHQIR 1.0 specifies:

- the core Python object model;
- the canonical type and attribute model;
- values, operations, blocks, regions, functions, and modules;
- operation schemas and operation registries;
- quantum resource-flow contracts;
- structured control-flow contracts;
- aggregate and array ownership semantics;
- AST-to-FHQIR lowering contracts;
- validation layers;
- symbolic-verifier integration points;
- deterministic text format and versioning;
- pass and rewrite safety rules;
- engineering acceptance and test requirements.

### 3.2 Explicitly out of scope for FHQIR 1.0

The core does not define:

- physical qubit, resonator, mode, or register indices;
- hardware topology, routing, scheduling, pulse timing, or target ISA;
- Fock cutoffs or qumode-to-qubit encodings;
- arbitrary aliasing or shared mutable quantum references;
- eager dense matrices attached to ordinary operations;
- full verification of measurement-dependent equivalence;
- unbounded-loop proof rules;
- production optimization policy;
- automatic differentiation;
- an ABI for a specific vendor runtime.
- QIR/LLVM or hardware emission;
- proof of measurement-feedback, general loops, recursion, or arbitrary non-Gaussian hybrid equivalence.

These features may be represented by later dialects or analyses, but MUST NOT alter the semantics of the FHQIR core.

### 3.3 Capability levels

The terms below are distinct and MUST NOT be shortened to a single claim that a feature is "supported":

```text
Representable  the object model and text format can preserve the construct
Validatable    independent IR validation can prove structural/type/ownership validity
Extractable    a verifier profile can translate it into a semantic model
Provable       the selected verifier can return Equivalent or NotEquivalent
Executable     a future backend adapter can emit it for a declared target
```

The required 1.0 capability matrix is:

| Feature | Representable | Validatable | Extractable | Provable |
|---|---:|---:|---:|---:|
| Pure classical exact function | yes | yes | yes | solver-bounded |
| Straight-line DV unitary | yes | yes | yes | yes |
| Straight-line Gaussian CV unitary | yes | yes | yes | yes |
| Coherently controlled DV/CV operation | yes | yes | yes | bounded profile |
| Registered hybrid unitary such as `CD`/`CR` | yes | yes | yes | bounded profile |
| General hybrid unitary such as `JC` | yes | yes | structural only | rule-dependent or `Unknown` |
| Classical symbolic `if` with unitary branches | yes | yes | case-split profile | bounded profile |
| Measurement-result-dependent `if` | yes | yes | no in 1.0 | `Unknown` |
| `while`/`for`, recursion | reserved | no in 1.0 | no | `Unknown` |
| Static quantum arrays | yes | yes | after explicit unpack | yes if the body is otherwise eligible |
| Dynamic quantum arrays | reserved | no in 1.0 | no | `Unknown` |
| Qudit operations | reserved | no in 1.0 | no | `Unknown` |

IR validity never implies verifier eligibility. Verifier ineligibility never makes an otherwise representable module malformed.

### 3.4 Architecture decision: verifier before backend

The project intentionally completes FHQIR and two-function equivalence verification before committing to QIR, LLVM, or a vendor backend. This ordering is accepted because semantic preservation and proof behavior are the primary research and engineering goals.

Consequences:

- no 1.0 document or test may claim hardware executability;
- qop semantics, resource flow, effects, exact parameters, control form, and output order must be preserved without relying on a backend interpretation;
- backend-specific handles, instructions, capabilities, and ABI decisions remain outside core types and attributes;
- the registry carries stable semantic IDs so a later emitter can add target mappings without redefining operation meaning;
- backend work starts only after the verifier acceptance criteria in Section 35 pass.

This is a sequencing decision, not a claim that backend integration is unnecessary. B1 must later define and test at least one vertical emission path before the overall compiler can be described as production executable.

---

## 4. Compiler Pipeline Position

The intended pipeline is:

```text
HyQF source
  -> Lexer / Parser
  -> AST with SourceSpan
  -> name, type, effect, and ownership checking
  -> SemanticModel
  -> FHQIR lowering
  -> FHQIR validation and freeze
  -> analyses / functional transforms
  -> symbolic verifier or optional backend adapter
```

FHQIR lowering MUST consume a successful semantic result. It MUST NOT silently repeat name resolution with different rules or infer ownership from source names alone.

---

## 5. Global Design Invariants

Every valid FHQIR module MUST satisfy all of the following.

1. **Single definition.** Every SSA value has exactly one definition: a block argument or an operation result.
2. **Dominance.** A value definition dominates every ordinary use.
3. **No quantum duplication.** Every linear value is consumed at most once on each executable path.
4. **No quantum loss.** A live linear value reaches a return, yield, loop exit, terminal consumer, or another linear owner.
5. **No implicit physical identity.** Quantum values represent logical resource versions, never hardware locations.
6. **Immutable values.** An operation creates successor values; it never mutates an existing SSA value.
7. **Explicit control flow.** Runtime `if` and loops remain structured regions and are never flattened into a fixed gate sequence.
8. **Explicit resource flow.** Every quantum operation declares how result resources relate to operand resources.
9. **Registry-driven operations.** Operation meaning is referenced by stable schema/semantic identifiers, not recognized by parser special cases.
10. **Symbolic preservation.** Symbolic expressions remain exact and inspectable until an explicit verifier or backend requests another representation.
11. **Backend isolation.** Core IR attributes contain only FHQIR-defined serializable values.
12. **Determinism.** Equivalent construction order produces deterministic printing, hashing, and validation output.
13. **Conservative verification.** Incomplete semantics result in `Unknown`, never an unsound proof.

---

## 6. Frontend Semantic Contract

Reliable FHQIR lowering requires more than global symbols and inferred effects.
Phase A-C now exposes the immutable `SemanticModel` below; Phase D MUST consume
it and MUST fail before IR construction if `SemanticModel.validate()` reports
an inconsistency.

```python
@dataclass(frozen=True)
class SemanticModel:
    program: ast.Program
    global_symbols: Mapping[SymbolId, SymbolFact]
    symbols: Mapping[SymbolId, SymbolFact]
    node_types: Mapping[NodeId, Type]
    resolved_symbols: Mapping[NodeId, SymbolId]
    binding_versions: Mapping[NodeId, BindingId]
    call_targets: Mapping[NodeId, CallableId]
    callable_signatures: Mapping[CallableId, OperationSignature]
    function_summaries: Mapping[CallableId, FunctionResourceSummary]
    function_effects: Mapping[str, frozenset[Effect]]
    flow_summaries: Mapping[NodeId, FlowSummary]
    ownership: OwnershipFacts
    array_shapes: Mapping[BindingId, ArrayShape]
    array_updates: Mapping[NodeId, ArrayUpdateFact]
    branch_joins: Mapping[NodeId, tuple[BranchJoin, ...]]
```

`OwnershipFacts` MUST record at least:

- each quantum binding version;
- the source occurrence that consumes it;
- the successor binding or terminal consumer;
- qop-call alias decisions;
- branch and loop-carried resource joins;
- static array unpack/repack relationships;
- whether a value exits by return, yield, break, or continue.

The lowering implementation MAY recompute local convenience data, but it MUST treat the semantic model as authoritative.

---

## 7. Core Object Model

### 7.1 Stable identifiers

The implementation MUST use typed identifiers rather than raw integers at API boundaries.

```python
@dataclass(frozen=True, order=True)
class ModuleId:
    value: int

@dataclass(frozen=True, order=True)
class FunctionId:
    value: int

@dataclass(frozen=True, order=True)
class BlockId:
    value: int

@dataclass(frozen=True, order=True)
class OperationId:
    value: int

@dataclass(frozen=True, order=True)
class ValueId:
    value: int
```

IDs are unique within their typed ID domain inside one module; `ValueId(1)` and `BlockId(1)` are distinct. No ID is serialized as semantic identity. Textual `%0` names are printer-assigned stable aliases and are not semantic hardware identifiers.

### 7.2 Module

```python
@dataclass
class IRModule:
    name: str
    version: IRVersion
    requirements: tuple[DialectRequirement, ...]
    symbol_table: IRSymbolTable
    symbol_declarations: list[IRSymbolDeclaration]
    functions: list[IRFunction]
    qop_declarations: list[IRQopDeclaration]
    opaque_declarations: list[IROpaqueDeclaration]
    attributes: AttributeMap
    source_map: SourceMap
```

A module owns all IDs, symbol declarations and constraint regions, operation schemas referenced by stable IDs, and source-map entries. Function and qop names MUST be fully qualified before serialization. Symbol constraints are pure, acyclic regions returning one `Bool`; they preserve source `symbol ... where ...` assumptions without embedding an untyped expression in an attribute.

### 7.3 Function

```python
@dataclass
class IRFunction:
    id: FunctionId
    name: QualifiedName
    signature: IRFunctionType
    body: Region | None
    effects: frozenset[Effect]
    resource_flow: ResourceFlowContract | None
    symbolic_summary_id: str | None
    resource_conversion_id: str | None
    linkage_version: SemanticVersion | None
    visibility: Visibility
    attributes: AttributeMap
    span: SourceSpan | None
```

An external function has `body = None` and MUST carry an explicit signature,
linkage version, and complete resource flow; its optional semantic-summary and
resource-conversion IDs are resolved by the host trust registry. Serialized
data cannot mark itself trusted. A defined function has exactly one top-level
region, no independent linkage version in 1.0, and its resource flow is
recomputed from the body and must agree with any cached field before freeze. A
source-defined function normally has no serialized symbolic summary ID because
its body is authoritative.

### 7.4 Region

```python
@dataclass
class Region:
    owner: Operation | IRFunction
    blocks: list[Block]
```

FHQIR uses regions to preserve structured control flow. Every core 1.0 region has exactly one block. Multi-block regions require a later CFG extension that defines successor operands, `cf.br`, `cf.cond_br`, and inter-block dominance; they are not accepted merely because the object model can store a block list.

A region MUST NOT capture a linear value implicitly. Every external linear input appears as an explicit parent-operation operand and an entry block argument. Classical captures SHOULD also be explicit so serialization and dependency analysis remain local.

### 7.5 Block

```python
@dataclass
class Block:
    id: BlockId
    arguments: list[BlockArgument]
    operations: list[Operation]
```

Every non-empty reachable block MUST end in exactly one terminator. No operation may appear after a terminator.

### 7.6 Value

```python
@dataclass
class Value:
    id: ValueId
    type: IRType
    owner: BlockArgumentOwner | OperationResultOwner
    uses: UseList
    span: SourceSpan | None
```

A `Value` is immutable after module freeze. `uses` is maintained by the builder/rewriter and is not part of semantic equality or text serialization.

### 7.7 Operation

```python
@dataclass
class Operation:
    id: OperationId
    opcode: OperationName
    operands: list[Value]
    results: list[Value]
    attributes: AttributeMap
    regions: list[Region]
    effects: frozenset[Effect]
    span: SourceSpan | None
```

The core operation object is generic. Its legal shape and semantics come from an `OperationSchema` resolved through the registry.

Arbitrary Python objects, closures, backend handles, SymPy nodes, NumPy arrays, and executable callbacks MUST NOT appear in `AttributeMap`.

### 7.8 Attributes and declarations

`AttributeMap` is an immutable mapping from canonical ASCII identifier keys to the following closed value union:

```text
BoolAttr
IntegerAttr
DecimalAttr
RationalAttr
ComplexAttr
StringAttr
TypeAttr
SymbolRefAttr(kind, qualified_name, version?)
ArrayAttr(element_type, values)
DictAttr(sorted_entries)
EnumAttr(domain, value)
OpaqueAttr(dialect, name, payload)
```

Nested raw dictionaries, host objects, NaN/infinity floats, and untyped strings standing in for symbols or types are invalid. `OpaqueAttr` is valid only in an explicitly optional extension container and prevents core freeze until its schema is installed. Attribute equality is structural; dictionary keys are unique and sorted only for canonical printing.

Module requirements and opaque declarations are closed data records:

```python
@dataclass(frozen=True)
class DialectRequirement:
    dialect: str
    version: SemanticVersion
    optional: bool

@dataclass(frozen=True)
class IROpaqueDeclaration:
    kind_id: str
    name: QualifiedName
    visibility: Visibility
    version: SemanticVersion
    payload: bytes
    attributes: AttributeMap
```

Top-level symbolic parameters and assumptions use typed declarations rather
than expression-valued attributes:

```python
@dataclass(frozen=True)
class IRSymbolDeclaration:
    name: QualifiedName
    type: IRType
    visibility: Visibility
    constraint: Region | None
    attributes: AttributeMap
    span: SourceSpan | None
```

The optional constraint is a pure, zero-argument region ending in one Boolean
`fhq.constraint_yield`. `IRSymbolTable` indexes symbol, qop, external-function,
defined-function, and opaque declarations by typed qualified identity; it is
not a second owner of those declarations.

Qop declarations have a complete serializable contract:

```python
@dataclass(frozen=True)
class IRQopDeclaration:
    callable_id: CallableId
    signature: IRFunctionType
    visibility: Visibility
    effects: frozenset[Effect]
    resource_flow: ResourceFlowContract
    symbolic_semantics_id: str | None
    resource_conversion_id: str | None
    schema_version: SemanticVersion
    attributes: AttributeMap
```

`QualifiedName` uses canonical `@namespace::name` components. Parsing, escaping, equality, linkage identity, and alpha-renaming rules are defined by `FHQIR_TEXT_FORMAT.md`. `Void` is source-level syntax for zero function results; it is not an IR type and no SSA value may have type `Void`.

---

## 8. Construction, Mutation, and Freeze

IR construction occurs in two states.

### 8.1 Mutable builder state

`IRBuilder` and `IRRewriter` MAY create operations, replace operands, split blocks, and maintain use lists. Mutations MUST be transactional: a failed rewrite leaves the module unchanged.

### 8.2 Frozen state

After validation, `module.freeze()` produces a read-only module suitable for hashing, caching, parallel analysis, symbolic verification, and serialization.

Passes MUST NOT mutate a frozen module. A transforming pass returns a new frozen module or explicitly opens a builder transaction.

---

## 9. Type System

FHQIR reuses HyQF semantic types where possible but defines an IR-specific closed hierarchy.

### 9.1 Public types

```text
Bool
Bit
Int
UInt
Float
Complex
Qubit
Qumode
Qudit<d>             extension-only; invalid in a core 1.0 module
Tuple<T...>
Array<T, extent?>
Function<(T...) -> (R...), quantum?>  reserved until the Phase F schema
```

`extent` is one of:

- a non-negative compile-time integer for classical arrays, or a positive
  compile-time integer for quantum-containing arrays;
- a symbolic shape value with an explicit constraint;
- `dynamic`.

The verification-first 1.0 implementation accepts quantum arrays only when semantic analysis proves a static extent. Classical arrays may be dynamic. Dynamic quantum arrays, `array.erase_extent`, and checked narrowing are reserved extension schemas and are rejected by core 1.0 validation.

### 9.2 Internal-only types

The closed hierarchy reserves the following internal types. A core module may use only those enabled by its IR version and feature set:

```text
ControlToken
ProofToken
ArrayUpdateToken<T, extent?>   reserved for the dynamic-array extension
OpaqueType<dialect, name, parameters...>
```

`ArrayUpdateToken` is not legal in a core 1.0 module. A later dynamic-array extension must make it linear, region-confined, non-storable, and consumable only by its matching array update terminator.

### 9.3 Linear type predicate

```text
is_linear(Qubit)                   = true
is_linear(Qumode)                  = true
is_linear(Qudit<d>)                = true
is_linear(Array<T, n>)             = is_linear(T)
is_linear(Tuple<T...>)             = any(is_linear(Ti))
is_linear(Function<...>)           = false when the Phase F schema is enabled
is_linear(classical primitive)     = false
```

A tuple or array containing a quantum value is one linear aggregate owner. Its children cannot be used independently until an explicit unpack operation consumes the aggregate.

### 9.4 Type interning

Types SHOULD be immutable and interned. Structural type equality MUST NOT depend on object identity.

---

## 10. Exact Constants and Symbolic Values

Symbolic verification requires exact literals. FHQIR MUST NOT reconstruct source decimals from Python `float` values.

Before Phase D lowering, AST literals SHOULD retain their original lexeme or use exact literal classes:

```python
IntegerLiteral(value: int)
DecimalLiteral(text: str)
RationalLiteral(numerator: int, denominator: int)
ComplexLiteral(real: ExactNumber, imag: ExactNumber)
```

FHQIR attributes support only canonical exact forms. Decimal text below is the
normalized exact value, not a host floating-point rendering:

```text
integer<42>
decimal<"125e-3">
rational<1, 8>
complex<rational<0,1>, rational<1,1>>
symbol<parameter, @demo::theta>
```

Ordinary symbolic arithmetic is represented by classical SSA operations such as `arith.add`, `arith.mul`, `arith.pow`, and `complex.conjugate`. The core does not embed SymPy. The symbolic verifier translates validated classical subgraphs into its own symbolic representation.

Top-level symbols are immutable module declarations containing:

- qualified name;
- classical type;
- optional pure constraint region returning one `Bool`;
- source span.

Quantum-typed top-level symbols are invalid. Original source numeric lexemes may
be retained in source-map metadata for diagnostics, while canonical semantic
attributes normalize equal decimal values to one spelling.

---

## 11. SSA and Use-Def Rules

### 11.1 Classical values

Classical SSA values may have any number of uses unless their type is an internal linear token.

### 11.2 Linear values

A linear value has at most one consuming use on each executable path. Reading a linear value is always a consuming operation; the core has no general-purpose quantum borrow.

Structured operations are special consuming uses:

- an `if` consumes each carried input once at the parent level;
- mutually exclusive region block arguments represent path-local ownership, not duplicated resources;
- a loop consumes its initial carried values once and transfers successors through backedges;
- a later dynamic-array update region receives exclusive element ownership through its versioned token schema.

### 11.3 Dominance

Validation computes dominance within each region and structured dominance across parent/child regions. A parent operation's operands dominate its region entry arguments. Region-local definitions do not escape except through explicit terminator operands.

### 11.4 Logical resource lineage

FHQIR may compute a `ResourceLineage` analysis for debugging and symbolic extraction. A lineage is a chain of logical SSA successors rooted at a function argument or allocation. It MUST NOT be interpreted as a physical device identity.

Lineage is derived from operation resource-flow contracts and is not a mutable field on `Value`.

---

## 12. Operation Schema Registry

Every opcode is resolved through a registry.

```python
@dataclass(frozen=True)
class OperationSchema:
    name: OperationName
    version: SemanticVersion
    operand_spec: tuple[TypeConstraint, ...]
    result_spec: tuple[TypeConstraint, ...]
    region_spec: tuple[RegionConstraint, ...]
    attribute_spec: Mapping[str, AttributeConstraint]
    traits: frozenset[OperationTrait]
    effect_rule: EffectRule
    resource_flow: ResourceFlowContract
    symbolic_semantics_id: str | None
```

Suggested traits include:

```text
Terminator
Pure
Linear
Quantum
Measurement
Allocation
RegionBranch
LoopLike
CallLike
SymbolicallyInterpretable
HasNoSideEffects
```

The serialized module stores schema names and semantic versions, never Python callback implementations. Host applications map trusted IDs to implementations.

Schema constraints are declarative. `TypeConstraint` is composed from exact type, type variable, one-of, same-as-operand, tuple layout, static-array element/extent, and linear/non-linear predicates. `RegionConstraint` declares region count, entry argument layout, allowed terminators, and capture policy. `EffectRule` is either a fixed set, union-of-nested, callee-summary, or one of a versioned closed set of formulas. A serialized schema cannot name a Python function as a validator.

Registry lookup uses `(operation_name, major_schema_version)`. Minor versions may add optional attributes only when old consumers can preserve them through an explicit extension container. The validator resolves each operation exactly once and records the resolved schema version in the frozen module.

Unknown schemas MAY be parsed as opaque operations for round-trip tooling, but:

- full validation reports them as unsupported unless an explicit opaque contract is present;
- symbolic verification returns `Unknown`;
- backend lowering requires declared support.

---

## 13. Quantum Resource-Flow Contracts

Every operation with quantum operands or results MUST declare a leaf-level resource-flow contract.

```python
class ResultOrigin:
    pass

@dataclass(frozen=True)
class Successor(ResultOrigin):
    input_path: ValuePath

@dataclass(frozen=True)
class Fresh(ResultOrigin):
    allocation_class: str

@dataclass(frozen=True)
class ResourceFlowContract:
    quantum_inputs: tuple[ValuePath, ...]
    quantum_outputs: Mapping[ValuePath, ResultOrigin]
```

`ValuePath` identifies a quantum leaf in an operand or result aggregate. It is interpreted relative to the declared type and is never an untyped integer list.

Canonical quantum-leaf flattening is defined recursively:

```text
qpaths(classical, prefix)       = ()
qpaths(Qubit, prefix)           = (prefix,)
qpaths(Qumode, prefix)          = (prefix,)
qpaths(Tuple<T...>, prefix)     = concat(qpaths(Ti, prefix + (i,)))
qpaths(Array<T, N>, prefix)     = concat(qpaths(T, prefix + (i,))) for i in 0..N-1
```

For both operation inputs and results, `prefix` starts with the zero-based
operand/result-list index. Tuple and static-array components append aggregate
indices. Thus the first leaf of result zero is `result[0]`, while the second
element inside an array returned as result zero is `result[0][1]`. Dynamic
quantum arrays have no finite leaf expansion and are outside core 1.0
validation. Frontend source-return paths that omit the sole result root are
converted by `TypeLayout`; they are not reused as serialized ABI paths.

All components that flatten source values, qop signatures, function ABIs, resource contracts, verifier wires, static-array pack/unpack, and printer annotations MUST call the same canonical `qpaths` implementation. No subsystem may independently reconstruct path order.

Rules:

1. A quantum input path appears at most once in `Successor` outputs.
2. Two outputs MUST NOT claim the same predecessor.
3. A `Fresh` output requires the `allocation` effect or an explicitly trusted resource-creation trait.
4. An input with no successor is terminally consumed.
5. A unitary qop has a bijection between quantum inputs and outputs and has no `Fresh` or terminal flow.
6. A non-destructive measurement normally maps its quantum output to the measured input and also produces classical data.
7. Resource-kind conversion requires an explicit trusted conversion trait; it is not inferred from unequal types.
8. `array.pack` maps each static-array output leaf to exactly one consumed element input leaf; `array.unpack` applies the inverse mapping. The aggregate SSA container does not create or erase quantum leaves.
9. A resource contract is complete only when every input leaf is either used by one `Successor` or explicitly terminal and every output leaf has exactly one `Successor` or `Fresh` origin.
10. Fresh flow contributes the `allocation` effect; terminal flow contributes
    the IR-level `terminal` effect. Lowering derives `terminal` from the current
    frontend resource summary until the source `Effect` enum exposes it.

Examples:

```text
H(Qubit) -> Qubit
  result[0] = Successor(argument[0])

CX(Qubit, Qubit) -> (Qubit, Qubit)
  result[0] = Successor(argument[0])
  result[1] = Successor(argument[1])

measure_z(Qubit) -> (Qubit, Bit)
  result[0] = Successor(argument[0])

discard(Qubit) -> ()
  terminal argument[0]

alloc_qubit() -> Qubit
  result[0] = Fresh("qubit")
```

The registry MUST reject a qop contract that duplicates a predecessor, creates an undeclared resource, or contradicts its signature/effects.

---

## 14. Core Operation Set

FHQIR 1.0 defines the following operation families. Their exact operand,
result, attribute, region, effect, resource-flow, and terminator constraints are
normative in `FHQIR_CORE_SCHEMAS.md`; the forms below are readable sketches.

### 14.1 Constants and symbols

```text
builtin.constant
symbol.ref
```

`builtin.constant` has no operands, one classical result, and a canonical exact-value attribute. `symbol.ref` references a declared immutable symbolic parameter.

### 14.2 Classical arithmetic and logic

```text
arith.add  arith.sub  arith.mul  arith.div  arith.mod  arith.pow
arith.eq   arith.ne   arith.lt   arith.le   arith.gt   arith.ge
logic.and  logic.or   logic.not
bit.and    bit.or     bit.xor
cast.bool  cast.int   cast.uint  cast.float  cast.complex
complex.conjugate
```

These operations are pure. Their type rules mirror the frontend type checker and MUST be revalidated in IR.

### 14.3 Allocation

```text
%q = quantum.alloc_qubit
%m = quantum.alloc_qumode
%a = quantum.alloc_array {element = Qubit, extent = 4}
```

Allocation produces fresh linear resources and carries `{allocation}`.

### 14.4 Generic qop application

```text
%q1 = quantum.apply(%q0) {callee = @std::H}
%q2 = quantum.apply(%theta, %q1) {callee = @std::RZ}
%q3, %m1 = quantum.apply(%alpha, %q2, %m0) {callee = @std::CD}
```

The callee is a stable qop declaration reference. Operand/result types, effects, and resource flow come from the registry. The operation MUST NOT contain a backend gate object.

Coherent control uses a separate operation:

```text
%c1, %q1 = quantum.controlled_apply(%c0, %q0)
    {callee = @std::X, control_count = 1, control_values = [1]}
```

The operation is unitary. Every control and target input has exactly one ordered successor output. `control_values` has one `0` or `1` entry per control and is part of semantics. The controlled operator is

```text
sum_b |b><b|_controls tensor (U if b == control_values else I)
```

for one selected control pattern. Multiple selected patterns require separate operations or an explicitly registered multiplexed-unitary schema. A controlled operation is verifier-eligible only when the referenced operation has trusted unitary symbolic semantics.

### 14.5 Measurement

```text
%q1, %bit = quantum.measure(%q0) {callee = @std::measure_z}
%m1, %n = quantum.measure(%m0) {callee = @std::measure_n}
```

Measurement is distinct from unitary application so analyses can reject or isolate it without inspecting arbitrary attributes. Destructive measurements omit a quantum successor only when the registered contract explicitly declares terminal consumption.

### 14.6 Function call

```text
%q1, %m1 = func.call(%q0, %m0, %alpha) {callee = @demo::evolve}
```

Calls consume all linear argument leaves. Defined functions receive a computed resource-flow summary. External calls require a declared summary and trust level.

Recursive quantum calls are unsupported in FHQIR 1.0 unless a later extension supplies a verified ownership/effect summary and termination contract. The validator rejects recursive cycles containing linear values by default.

### 14.7 Return

```text
func.return %q1, %result
```

`func.return` is a terminator. Its operands must exactly match the function ABI layout and transfer ownership out of the function.

### 14.8 Functional transforms

Reserved operations are:

```text
functional.adjoint
functional.controlled
functional.compose
functional.repeat
```

They hold function references and symbolic transform parameters, never eagerly expanded gates. Their eligibility rules use function effect summaries. These operations belong to Phase F but their representation is reserved now to avoid redesigning function values.

---

## 15. Source Aggregate Layout

Source tuples may be nested while IR operations use ordered flat operand/result lists. Lowering therefore uses an immutable `ValueTree` helper.

```python
@dataclass(frozen=True)
class ValueTree:
    source_type: Type
    leaves: tuple[Value, ...]
    layout: TypeLayout
```

`ValueTree` is not an independently ownable IR value. It is a compiler-side view mapping a source value shape to SSA leaves.

Rules:

- tuples are recursively flattened into ordered leaves for function and qop ABI;
- tuple structure is preserved by `TypeLayout` and source-map metadata;
- arrays remain one aggregate SSA value unless explicitly unpacked;
- an explicit first-class tuple needed by a generic operation uses `aggregate.pack_tuple` and `aggregate.unpack_tuple`;
- pack consumes all linear children; unpack consumes the aggregate and produces unique children.

The same canonical flattening function MUST be used by signatures, calls, returns, printer annotations, and symbolic extraction.

---

## 16. Array Semantics

Quantum arrays are linear containers. FHQIR MUST NOT model `array[index]` as a copyable quantum reference.

### 16.1 Classical arrays

Classical arrays may use:

```text
array.create
array.get
array.set
array.length
```

`array.get` is non-consuming only when the element type is non-linear.

### 16.2 Static quantum arrays

A statically sized quantum array may be consumed by:

```text
%q0, %q1 = array.unpack %qs : Array<Qubit, 2>
%qs2 = array.pack %q0n, %q1 : Array<Qubit, 2>
```

`array.unpack` consumes the whole array. Every returned element is independently linear. `array.pack` consumes every element and creates one new linear aggregate.

Current surface programs that extract all statically known elements and later rebuild the array lower to one unpack and one pack, even if extraction statements are separated in the AST. The semantic model supplies the proven extraction/reassembly facts.

### 16.3 Atomic element update

Core 1.0 does not use a token region for a compile-time index. Static source updates such as `let qs[0] = H(qs[0]);` lower canonically to whole-container unpack, element transformation, and repack:

```text
%q0, %q1 = array.unpack %qs0 : Array<Qubit, 2>
%q0n = quantum.apply(%q0) {callee = @std::H}
%qs1 = array.pack %q0n, %q1 : Array<Qubit, 2>
```

Grouped updates unpack once, transform each selected element, and pack once. The validator checks:

- `array.unpack` consumes the only aggregate owner;
- it produces exactly the statically declared number and types of linear leaves;
- each leaf is consumed exactly once by a transform, terminal operation, or the matching `array.pack`;
- `array.pack` consumes every declared element position exactly once and creates one complete successor aggregate;
- no partial aggregate may cross a function, call, branch, loop, or return boundary.

The frontend's authoritative `ArrayUpdateFact` records select the changed positions and prove that the source binding is complete before and after the update. Runtime-indexed `array.update` and `ArrayUpdateToken` belong to the deferred dynamic-array extension and require an explicit bounds policy plus a separate token-confinement proof.

### 16.4 Forbidden array states

A partially unpacked array is not a public function-boundary value. Array elements may exist temporarily in one straight-line block between their dominating `array.unpack` and consuming `array.pack`, but cannot cross calls, returns, ordinary region yields, or block boundaries in core 1.0.

Returning, storing, or calling with an incomplete quantum array is invalid.

---

## 17. Structured If

Canonical form:

```text
%q1 = scf.if %condition carry(%q0) -> (Qubit) {
  ^then(%qt: Qubit):
    %q2 = quantum.apply(%qt) {callee = @std::H}
    scf.yield %q2
  ^else(%qe: Qubit):
    scf.yield %qe
}
```

Rules:

1. The condition is `Bool`.
2. Every outer linear value used by a branch is an explicit carried operand.
3. Both region entry blocks receive path-local arguments corresponding to carried operands.
4. A source `if` without `else` gets an explicit pass-through else region.
5. Every branch reaching the parent continuation ends in `scf.yield` with identical arity and types.
6. A branch may terminate with `func.return`, `scf.break`, or `scf.continue` when context permits; such a branch does not reach the parent continuation.
7. Results are defined on all paths that reach the continuation. SSA users after the operation are unreachable from non-yielding branches.
8. Branch-local linear values must be yielded, returned, terminally consumed, or diagnosed as leaks.
9. If a branch may `func.return`, every linear value live at the parent `if` is
   carried so that the returning region can account for it. If all branches
   return, the parent continuation is explicitly terminated by a proven
   `cf.unreachable` and the `scf.if` has no results.

The `scf.if` operation carries `{control}` plus the union of nested effects.

### 17.1 Three distinct forms of control

FHQIR MUST preserve the following distinction because they do not have the same quantum semantics:

1. **Coherent quantum control.** A control `Qubit` remains unmeasured and selects a unitary operation coherently. This is represented by `quantum.controlled_apply`, not by `scf.if`.
2. **Classical symbolic selection.** A classical `Bool` parameter or exact symbolic predicate selects one of two unitary bodies. It remains `scf.if`; the bounded verifier may prove it by checking both predicate cases under the same assumptions.
3. **Runtime or measurement feedback.** A measurement result selects a branch. This denotes a quantum instrument/channel with classical feedback and returns `Unknown` in verifier 1.0.

It is unsound to replace forms 2 or 3 with coherent quantum control. An `scf.if` may be rewritten to `quantum.controlled_apply` only when a prior semantics-preserving transformation proves that its condition is an unmeasured control-qubit projection, both branches are unitary, no branch observes or discards the control, and the transformation preserves relative phase. The ordinary HyQF `if (condition: Bool)` syntax does not satisfy this rule by itself.

---

## 18. Structured While

This section reserves the semantic contract for a later extension. `scf.while` is not a legal core 1.0 operation and does not block the equivalence-verifier milestone.

Canonical form:

```text
%q_final = scf.while (%q_iter = %q0) -> (Qubit) {
  ^condition(%qc: Qubit):
    %c = func.call @condition()
    scf.condition %c, %qc
  ^body(%qb: Qubit):
    %qn = quantum.apply(%qb) {callee = @std::H}
    scf.continue %qn
}
```

Rules:

1. Initial operands are consumed by the `scf.while` operation.
2. Condition block arguments are loop-carried ownership versions.
3. `scf.condition false, values...` yields final operation results.
4. `scf.condition true, values...` transfers values to body arguments.
5. `scf.continue` transfers successor values to the next condition evaluation.
6. `scf.break` transfers values directly to loop results.
7. Every backedge and break edge matches the loop result layout and types.
8. A body path may use `func.return`; that path exits the containing function.
9. Loop-carried linear shape is invariant even when concrete SSA IDs change.
10. The core represents the loop; proof of termination is not required for execution semantics.

FHQIR can represent `break/continue` with live quantum values only through explicit carried operands. The current Phase C conservative rejection may be relaxed after lowering and validation implement these contracts.

---

## 19. Structured For

This section reserves the semantic contract for a later extension. `scf.for` is not a legal core 1.0 operation. It is a convenience operation for classical iterables/ranges with explicit loop-carried values and follows the same linear backedge rules as `scf.while`.

The canonicalization pass MAY lower `scf.for` to `scf.while`. Compile-time unrolling is an optional later transformation and MUST preserve source locations and linear ownership.

Dynamic iteration over a quantum array is not implicit borrowing. It requires an array-specific linear iteration operation or atomic update semantics.

---

## 20. Early Exits and Region Terminators

Legal terminators are context-sensitive:

```text
func.return
scf.yield
scf.condition
scf.continue
scf.break
array.yield
cf.unreachable
```

Core 1.0 enables `func.return`, `scf.yield`, and `cf.unreachable`. Loop and dynamic-array terminators in this list are reserved until their feature schemas are enabled.

The validator computes each region's allowed successor set. A terminator either:

- transfers values to a parent continuation;
- transfers values to a loop edge;
- exits the function;
- declares the path unreachable.

Every transferred linear value is consumed by the terminator. Non-transferred live linear values on that path are leaks.

This multi-exit structured model permits one `if` branch to return while another yields to the continuation without flattening the source `if` into a gate list.

---

## 21. Function ABI and Calls

### 21.1 Canonical layout

Function arguments and results use the canonical `TypeLayout` flattening rule.
The serialized function signature records the flattened IR ABI types. Optional
source-map metadata records the logical source tuple tree and diagnostic names;
that metadata does not affect calls, resource paths, semantic equality, or body
hashing. An intentionally first-class `Tuple` value remains one ABI entry and
is not confused with a source tuple flattened by lowering.

### 21.2 Effect summary

Function effects are recomputed from the body and call graph. Serialized/inferred effects are checked, not blindly trusted.

### 21.3 Resource summary

For each function, analysis computes:

```python
@dataclass(frozen=True)
class FunctionResourceSummary:
    callable_id: CallableId
    resource_flow: ResourceFlowContract | None
    terminal_inputs: tuple[ValuePath, ...]
    complete: bool
    reason: str | None
```

A straight-line unitary qfunc normally has a bijective successor mapping. A function containing allocation may have fresh results. A terminal consumer may omit input successors.

This summary proves ownership lineage only. It is not a symbolic summary of the function's operator. A non-inlined call is verifier-interpretable only when it additionally references a trusted `FunctionSemanticSummary` containing a versioned semantic expression or a separately checkable proof artifact. A resource summary alone MUST NOT justify functional equivalence.

### 21.4 Calls and inlining

Symbolic verification MAY inline defined calls. It MUST detect recursion and enforce an inlining budget. When not inlined, a call is interpretable only if a trusted symbolic summary exists.

### 21.5 Module closure and linking

A core-valid module is symbolically closed: every `SymbolRefAttr` resolves to a
declaration in that module. Cross-module source imports are resolved before
freeze by a deterministic linker that copies or deduplicates declarations.
Two declarations with the same public qualified name are merged only when
their kind, version, signature, effects, resource flow, semantic ID, conversion
ID, and relevant attributes are structurally equal; otherwise linking reports
`IR_LINKAGE_CONFLICT`. Defined function bodies with the same public name are
never silently selected by order.

Private declarations are renamed during linking with deterministic
module-qualified identities. Source locations and original display names remain
diagnostic metadata. The two-function verifier may compare functions from two
separately frozen modules; it does not require destructive module merging and
uses the query's explicit symbol correspondence for different public names.

---

## 22. AST-to-FHQIR Lowering

Lowering is deterministic and source-map preserving.

### 22.1 Environment

The lowerer maintains:

```text
BindingId -> ValueTree
SymbolId  -> module/function/qop reference
Control context -> allowed terminators
```

Source names are diagnostic labels only. Binding IDs from the semantic model select values.

### 22.2 Let and rebinding

Source:

```text
let q = H(q);
```

Lowering:

```text
%q1 = quantum.apply(%q0) {callee = @std::H}
```

The environment changes from the old `q` binding ID to the new binding ID. No IR mutation occurs.

### 22.3 Renamed successor

```text
let p = H(q);
```

also lowers to one successor value. The source map records that `%q1` is named `p`; the old `q` binding remains consumed for diagnostics.

### 22.4 Tuple destructuring

Qop multi-results bind directly through `TypeLayout`. A materialized tuple is unpacked by an explicit consuming aggregate operation.

### 22.5 Allocation

Allocation lowers to fresh-resource operations. A statically known array extent is retained in the IR type.

### 22.6 Calls

The semantic model supplies the exact callable target. The lowerer MUST NOT resolve calls by string lookup again.

### 22.7 If

The lowerer obtains branch carried values and joins from `OwnershipFacts`. Missing else branches are synthesized as pass-through regions. Branch-local source rebindings become yielded successor values.

### 22.8 While and for

Core 1.0 lowering reports `LoweringUnsupported` for `while`, `for`, live `break`, and live `continue`. The reserved extension lowerer will turn loop-carried binding versions into operation operands and block arguments and emit explicit `condition`, `continue`, and `break` terminators.

### 22.9 Return

Return expressions are flattened according to the function result layout and emitted as `func.return` operands.

### 22.10 Unsupported source features

If semantic analysis accepted syntax whose IR semantics are not enabled, lowering fails with `LoweringUnsupported`; it MUST NOT emit malformed or partially interpreted IR.

---

## 23. IR Validation

Validation runs in deterministic layers and returns all safely discoverable diagnostics.

### 23.1 Structural validation

- unique IDs;
- valid parent ownership;
- no operation in multiple blocks;
- terminator placement;
- valid region ownership;
- valid symbol references.

### 23.2 Schema validation

- known opcode/schema version;
- operand, result, region, and attribute counts;
- required attributes present;
- unknown attributes rejected unless schema permits extensions.

### 23.3 Type validation

- operand/result constraints;
- function call signature;
- return/yield/loop edge layouts;
- array extent compatibility;
- internal token confinement.

### 23.4 SSA validation

- one definition per value;
- dominance;
- no use before definition;
- no cross-region escape except through terminators.

### 23.5 Linear ownership validation

- at most one consuming use per path;
- no unconsumed live value at exits;
- correct structured branch transfer;
- correct loop-carried transfer;
- aggregate pack/unpack ownership;
- static-array unpack/pack completeness and element-position bijection;
- no duplicated resource-flow predecessor.

The validator implements a forward ownership transfer, not a textual use count:

```text
OwnershipState = ValueId -> Available | Consumed(operation_id) | Transferred(edge_id)

consume(v, owner):
    require is_linear(v.type)
    require state[v] == Available
    state[v] = Consumed(owner)

transfer(edge, operands, block_arguments):
    require qpaths(types(operands)) == qpaths(types(block_arguments))
    consume every linear operand exactly once
    initialize every corresponding linear block argument as Available
```

An ordinary operation consumes each linear operand and creates each linear result as `Available`. A structured parent operation consumes carried values once; each mutually exclusive region starts from a separately transferred state. Every reachable terminator must leave no untransferred `Available` linear value in its region. Joins compare transferred layouts, not concrete `ValueId`s.

For a loop schema, validation requires exact equality of canonical layouts across initial operands, condition arguments, true-edge values, body arguments, every continue edge, every break edge, and loop results. Each edge is validated by `transfer`. A fixed point is reached over finite ownership states; changing SSA IDs across iterations does not change layout. Core 1.0 rejects loop schemas until this algorithm and its negative fixtures are implemented.

### 23.6 Effect validation

- operation effects match schemas;
- function effects equal normalized transitive body effects;
- a pure function contains no non-pure operations;
- unitary-only transforms satisfy eligibility constraints.

### 23.7 Resource-flow validation

- every quantum output has one legal origin;
- unitary contracts are bijective;
- fresh outputs are authorized;
- terminal consumption is explicit;
- call summaries match defined bodies.

### 23.8 Validation API

```python
@dataclass(frozen=True)
class IRDiagnostic:
    code: str
    severity: DiagnosticSeverity
    message: str
    span: SourceSpan | None
    operation_id: OperationId | None
    notes: tuple[DiagnosticNote, ...]

def validate_module(module: IRModule) -> tuple[IRDiagnostic, ...]: ...
```

No downstream consumer may proceed when an error-severity diagnostic exists.

Compiler mode does not lower after any frontend error and never exposes a partially valid module as frozen. An optional IDE recovery mode may construct poison placeholders for additional diagnostics, but such a module is non-serializable, non-hashable, non-verifiable, and non-emittable.

---

## 24. Symbolic Verifier Integration

### 24.1 Verification question

The verifier answers one explicit question:

```text
verify(f, g, mode, parameter_correspondence, assumptions)
```

A source `verify` declaration is a driver request, not an executable FHQIR operation. Lowering resolves both function references and produces a `VerificationQuery` beside the frozen modules. Proof results and caches likewise remain verifier artifacts rather than mutable module attributes.

```python
@dataclass(frozen=True)
class VerificationQuery:
    left: CallableId
    right: CallableId
    mode: VerificationMode
    parameter_pairs: tuple[tuple[AbiPath, AbiPath], ...]
    symbol_pairs: tuple[tuple[QualifiedName, QualifiedName], ...]
    assumptions: tuple[SymbolicExpr, ...]
    assumption_policy: AssumptionPolicy
    limits: VerificationLimits
```

`AbiPath` uses the same type-directed aggregate indexing convention as `ValuePath` but may address classical as well as quantum parameter leaves.

where `f` and `g` are defined functions in validated, frozen modules. Verification is rejected as `Unknown(INCOMPATIBLE_INTERFACE)` unless:

- logical parameter and result types match after an explicit parameter correspondence;
- canonical quantum input and output leaf layouts match;
- both resource summaries are complete, bijective, and contain no `Fresh` or terminal quantum leaves;
- output leaf order is identical, or an explicit expected output permutation is part of the query;
- all free symbols are paired by the query or have the same fully qualified identity;
- the combined assumption set is well typed and satisfiable within the configured assumption solver.

`AssumptionPolicy` is one of:

```text
EquivalentContracts  default; prove paired reachable symbol constraints define
                     the same domain before comparing function bodies
Intersection         compare only where query assumptions and both functions'
                     constraints hold; record that restricted domain in proof
```

Under `EquivalentContracts`, inability to prove contract-domain equivalence is
`Unknown(INCOMPATIBLE_ASSUMPTIONS)`. Under `Intersection`, an unsatisfiable or
undecidable intersection is `Unknown`; it never yields vacuous equivalence.
The verifier does not silently strengthen a query by using only one function's
preconditions.

Both functions must be quantum-effect-safe: no reachable operation may have allocation, measurement, terminal-consumption, or unknown effects. Straight-line and coherent-control profiles require unitary quantum operations; symbolic classical case splitting additionally permits the `control` effect produced by eligible `scf.if` operations. Pure classical parameter computation is allowed and does not weaken unitary eligibility.

For eligible unitary functions, ABI leaf order defines

```text
H_in  = tensor(H(type(input_leaf_i)))
H_out = tensor(H(type(output_leaf_i)))
```

and resource flow defines the logical wire permutation between them. The denotation `[[f]]` includes this output permutation; source variable names and physical device indices are irrelevant.

Verification modes are:

```text
Exact          prove [[f]] = [[g]]
GlobalPhase    prove [[f]] = exp(i * phi(parameters)) [[g]] for a real expression phi
```

The equality must hold for every parameter valuation satisfying the assumptions. Decimal source literals denote exact rationals, not binary floating-point approximations. An inconsistent or undecidable assumption set returns `Unknown`; the verifier does not use vacuous truth to report `Equivalent`.

Global phase may be removed exactly once from the root denotation after all composition, tensoring, control, condition, and output permutation have been applied. It MUST NOT be discarded inside `Controlled`, `Conditional`, or hybrid-block entries: a phase on the target of a controlled operation becomes an observable relative phase between control sectors.

### 24.2 Control eligibility

The verifier treats control according to Section 17.1:

- `quantum.controlled_apply` remains a unitary operator and is eligible when its base semantic operation is eligible;
- an `scf.if` whose condition depends only on immutable classical parameters may be handled by bounded symbolic case splitting when both branches are unitary and yield identical layouts;
- an `scf.if` influenced by measurement, runtime input not covered by the symbolic solver, allocation, terminal consumption, or side effects returns `Unknown`;
- loops, recursion, and general early-exit control return `Unknown` in 1.0.

Classical case splitting does not convert the branch to a quantum controlled gate. The verifier builds a reduced decision graph over exact Boolean predicates, discards branches proven unsatisfiable under the assumptions, and proves operator equivalence independently in every remaining leaf. Exceeding the predicate or solver budget returns `Unknown(BUDGET_EXHAUSTED)`.

### 24.3 Exact symbolic expressions

The verifier uses a closed, typed expression DAG. The required scalar domains are `Bool`, exact `Integer`, exact `Real`, and exact `Complex`. Required nodes are:

```text
constant  parameter  add  multiply  negate  integer_power
divide    sqrt       conjugate  real_part  imaginary_part
exp       exp_i      sin        cos        sinh       cosh
eq        ne         lt         le         gt         ge
and       or         not
```

Every node has a canonical operand order where mathematically commutative, an explicit result type, and a versioned normalization rule. Division records a nonzero precondition. Rewrites involving transcendental functions require a trusted identity rule; numerical approximation is never a proof of symbolic equality.

Top-level `symbol` constraints and query assumptions are normalized into an `AssumptionSet`. Every proof step that depends on an assumption records the exact assumption ID. Host CAS software may propose simplifications, but only rules recognized by the trusted proof checker may establish equality.

### 24.4 Semantic domains

The extracted representation is a typed operator DAG rather than a flat gate-name list:

```python
@dataclass(frozen=True)
class SymbolicProgram:
    parameters: tuple[SymbolicParameter, ...]
    assumptions: AssumptionSet
    input_wires: tuple[SymbolicWire, ...]
    operator: OperatorExpr
    output_wires: tuple[SymbolicWire, ...]
    classical_outputs: tuple[SymbolicExpr, ...]

class OperatorExpr:
    input_signature: QuantumSignature
    output_signature: QuantumSignature
    phase: SymbolicExpr
```

Required operator nodes include `Identity`, `PrimitiveDV`, `GaussianCV`, `Controlled`, `HybridPrimitive`, `Compose`, `Tensor`, `Permute`, and `Conditional`. Composition order and tensor order are explicit and never inferred from source names.

Classical function results are part of the denotation. For a verifier-eligible
function they are exact expression-DAG roots ordered by result ABI position.
Two functions with equal quantum operators but unequal classical results are
not equivalent. Pure classical functions use `Identity` on an empty quantum
signature and compare only `classical_outputs`; `GlobalPhase` then reduces to
ordinary exact equality.

#### 24.4.1 DV convention

The qubit computational basis is ordered `|0>`, `|1>`. Multi-qubit basis order follows quantum ABI leaf order with the first leaf as the most significant tensor factor. Standard semantics include:

```text
H         = (1/sqrt(2)) [[1, 1], [1, -1]]
X         = [[0, 1], [1, 0]]
RZ(theta) = diag(exp(-i*theta/2), exp(i*theta/2))
CX        = |0><0| tensor I + |1><1| tensor X
```

If operation `U1` executes before `U2`, the accumulated Schrödinger operator is
`U2*U1`. Tensor factors follow ABI leaf order; they are never sorted by source
name. Changing a parameter sign, multiplication order, tensor order, or
control/target order requires a new semantic version.

#### 24.4.2 CV convention

Each `Qumode` has annihilation operator `a` with `[a_j, a_k^dagger] = delta_jk`. FHQIR fixes `hbar = 1`,

```text
x = (a + a^dagger) / sqrt(2)
p = (a - a^dagger) / (i*sqrt(2))
```

and orders quadratures as `(x0, p0, x1, p1, ...)` according to ABI mode order. Standard operation semantics are:

```text
D(alpha)       = exp(alpha*a^dagger - conjugate(alpha)*a)
R(theta)       = exp(-i*theta*a^dagger*a)
S(zeta)        = exp((conjugate(zeta)*a^2 - zeta*(a^dagger)^2) / 2)
BS(theta, phi) = exp(theta*(exp(i*phi)*a*b^dagger
                            - exp(-i*phi)*a^dagger*b))
```

The corresponding `U^dagger r U = S*r + d` data is normative. Write
`alpha = x + i*y`, `zeta = r*exp(i*phi)`, `c = cos(theta)`, and
`s = sin(theta)`:

```text
D(alpha):
  S = I2
  d = sqrt(2) * [x, y]^T

R(theta):
  S = [[ cos(theta),  sin(theta)],
       [-sin(theta),  cos(theta)]]
  d = 0

S(zeta):
  S = [[cosh(r) - cos(phi)*sinh(r), -sin(phi)*sinh(r)],
       [-sin(phi)*sinh(r), cosh(r) + cos(phi)*sinh(r)]]
  d = 0

BS(theta, phi), on (xa, pa, xb, pb):
  S = [[ c,  0, -s*cos(phi), -s*sin(phi)],
       [ 0,  c,  s*sin(phi), -s*cos(phi)],
       [ s*cos(phi), -s*sin(phi), c, 0],
       [ s*sin(phi),  s*cos(phi), 0, c]]
  d = 0
```

For symbolic `zeta = x + i*y`, extraction defines
`r = sqrt(x^2 + y^2)` and, under `r != 0`, `cos(phi) = x/r` and
`sin(phi) = y/r`; the exact `r = 0` case is the identity and is handled before
division. Failure to decide that case within the assumption budget returns
`Unknown(UNDECIDABLE_ASSUMPTION)`.

Gaussian composition follows program order. If `U_total = U2*U1`, then:

```text
S_total = S2*S1
d_total = S2*d1 + d2
```

The phase provider also records Weyl phases; in particular
`D(alpha)D(beta) = exp(i*Im(alpha*conjugate(beta)))D(alpha+beta)` under these
definitions. This phase is retained inside controls and conditionals.

Gaussian extraction uses the Heisenberg convention `U^dagger r U = S*r + d` and produces `GaussianUnitary(S, d, phase, phase_status, convention_id)`. `S`, `d`, and resolved phases contain exact symbolic expressions. Composition order is fixed by program execution order and tested independently.

The global-phase Gaussian profile is complete within the supported symbolic solver when all entries of `(S, d)` can be decided. Exact Gaussian equivalence additionally requires `phase_status = RESOLVED` on both sides and equality of the accumulated phase. Providers must retain the Weyl phase introduced by displacement composition. General metaplectic phase resolution may be unavailable; in that case exact mode returns `Unknown(PHASE_UNRESOLVED)` rather than comparing only `(S, d)`.

No Fock cutoff is used for Gaussian proofs. A Qumode operation without trusted Gaussian or hybrid semantics returns `Unknown(UNSUPPORTED_SEMANTICS)`.

#### 24.4.3 Hybrid convention

A mixed `QuantumSignature` retains the original ordered sequence of `Qubit` and `Qumode` leaves. For block-matrix normalization only, the verifier applies an explicit canonical `Permute` that groups qubit factors in filtered ABI order before qumode factors in filtered ABI order. The inverse permutation is included at the output. This regrouping is part of the proof trace and MUST NOT silently change function output order.

For a qubit control followed by target operator `G`, coherent control means:

```text
Controlled(G) = |0><0| tensor I + |1><1| tensor G
```

HyQF 1.0 defines:

```text
CD(alpha, q, m) = Controlled_q(D_m(alpha))
CR(theta, q, m) = Controlled_q(R_m(theta))
```

Consequently, circuits built from DV operations, Gaussian CV operations, `CD`, `CR`, and nested coherent controls are eligible for the bounded controlled-hybrid profile. Extraction uses a finite `HybridBlockMatrix` indexed by input and output DV computational-basis states. Each matrix entry is a canonical finite sum of `(exact scalar coefficient, GaussianUnitary)` terms. DV gates mix rows and columns; controlled Gaussian gates multiply selected entries by Gaussian operators; composition performs exact block-matrix multiplication and collects identical canonical Gaussian terms. Because the number of blocks and terms can grow exponentially, qubit, block, and term budgets are mandatory. Equality is proved only when every corresponding canonical entry is proved equal; failure to normalize two sums is `Unknown`, not evidence of inequality.

The registered Jaynes-Cummings primitive uses the versioned convention

```text
JC(theta, phi)
  = exp(-i*theta*(exp(i*phi)*sigma_plus*a
                  + exp(-i*phi)*sigma_minus*a^dagger))
```

It is non-Gaussian. Version 1.0 preserves it as an exact `HybridPrimitive` and supports only trusted structural rules such as identity parameter elimination, adjoint cancellation, and composition of operations with an identical generator and wire support. A mismatch not decided by those rules returns `Unknown`; Fock truncation is not silently introduced.

### 24.5 Semantic registry and trust

The verifier uses a trusted registry keyed by `symbolic_semantics_id`:

```python
@dataclass(frozen=True)
class SymbolicOperationSpec:
    semantic_id: str
    version: SemanticVersion
    domain: DV | GAUSSIAN_CV | CONTROLLED_HYBRID | OPAQUE_UNITARY
    parameter_types: tuple[Type, ...]
    quantum_signature: QuantumSignature
    definition: SemanticDefinitionId
    rewrite_rules: tuple[RuleId, ...]
    matrix_provider_id: str | None
    convention_id: str
```

The registry entry must agree with the qop type, resource-flow contract, and unitary effects before extraction. Serialized IR stores data IDs only. Executable providers are loaded from a trusted host registry and return closed semantic AST nodes, never arbitrary proof results.

The standard registry binds at least the following immutable semantic identities:

| Semantic ID | Domain | Normative definition |
|---|---|---|
| `hyqf.std.h.v1` | DV | Section 24.4.1 `H` |
| `hyqf.std.x.v1` | DV | Section 24.4.1 `X` |
| `hyqf.std.rz.v1` | DV | Section 24.4.1 `RZ` |
| `hyqf.std.cx.v1` | DV | Section 24.4.1 `CX` |
| `hyqf.std.d.v1` | Gaussian CV | Section 24.4.2 `D` |
| `hyqf.std.r.v1` | Gaussian CV | Section 24.4.2 `R` |
| `hyqf.std.s.v1` | Gaussian CV | Section 24.4.2 `S` |
| `hyqf.std.bs.v1` | Gaussian CV | Section 24.4.2 `BS` |
| `hyqf.std.cd.v1` | controlled hybrid | Section 24.4.3 `CD` |
| `hyqf.std.cr.v1` | controlled hybrid | Section 24.4.3 `CR` |
| `hyqf.std.jc.v1` | opaque hybrid unitary | Section 24.4.3 `JC` |

Any change to matrix sign, tensor order, quadrature normalization, control polarity, or parameter interpretation requires a new semantic ID version and invalidates old proof-cache entries.

Defined calls are either inlined under a recursion/depth/size budget or replaced by a trusted, versioned `FunctionSemanticSummary` whose proof is checked against the callee body hash. A `FunctionResourceSummary` is insufficient for this purpose.

### 24.6 Verification procedure

The normative high-level procedure is:

```text
1. Validate and freeze both modules.
2. Check interface, parameter correspondence, assumptions, and resource bijection.
3. Inline eligible calls or validate trusted function semantic summaries.
4. Extract typed operator DAGs using canonical resource lineage and wire order.
5. Partition classical symbolic conditions within the configured case budget.
6. Normalize DV, Gaussian CV, controlled-hybrid, and opaque segments using only trusted rules.
7. Compare canonical forms and accumulated phases.
   Compare ordered classical result expressions under the same assumptions.
8. Optionally run the exact small-DV matrix fallback.
9. Replay the proof with the trusted checker.
10. Return a result with evidence or a precise Unknown reason.
```

All limits are part of verifier configuration and proof-cache identity. Exhaustion never returns a partial `Equivalent` or `NotEquivalent` result.

### 24.7 Result domain

```python
class VerificationStatus(Enum):
    EQUIVALENT = "equivalent"
    NOT_EQUIVALENT = "not_equivalent"
    UNKNOWN = "unknown"

@dataclass(frozen=True)
class VerificationResult:
    status: VerificationStatus
    mode: VerificationMode
    reason: UnknownReason | None
    proof: ProofArtifact | None
    counterexample: Counterexample | None
```

The stable 1.0 reason codes are:

```text
INCOMPATIBLE_INTERFACE       INCOMPATIBLE_ASSUMPTIONS
UNSUPPORTED_SEMANTICS        NON_UNITARY_EFFECT
MEASUREMENT_FEEDBACK         LOOP_OR_RECURSION
INCOMPLETE_RESOURCE_FLOW     UNDECIDABLE_ASSUMPTION
PHASE_UNRESOLVED             MISSING_SEMANTIC_PROVIDER
BUDGET_EXHAUSTED             OPAQUE_EXTENSION
INTERNAL_PROOF_REJECTED
```

Implementations may attach structured details but must not change the meaning
of a code within IR/verifier version 1.0.

`Equivalent` requires successful replay of trusted rewrites, equality in a declared complete canonical domain such as global-phase Gaussian `(S, d)` form, a phase-resolved exact Gaussian certificate, or exact finite-DV calculation.

`NotEquivalent` requires an exact witness, a differing invariant in a declared complete domain, or an exact finite-DV matrix witness. For symbolic parameters, the witness includes a satisfying exact parameter assignment and the assumptions it satisfies.

Structural mismatch after incomplete normalization returns `Unknown`, not `NotEquivalent`. Required `UnknownReason` values include incompatible interface, incompatible assumptions, unsupported semantics, non-unitary effect, measurement feedback, loop/recursion, incomplete resource flow, undecidable assumptions, unresolved phase, missing semantic provider, and budget exhaustion.

### 24.8 Exact matrix fallback

The matrix fallback is restricted to DV-only functions below configured wire and expression-size limits. It uses exact algebraic entries where supported, follows the tensor convention in Section 24.4.1, and includes the output permutation. Matrices are verifier-local and never attached to ordinary FHQIR operations.

Floating-point sampling may find candidate counterexamples but cannot establish equivalence. A candidate becomes `NotEquivalent` only after exact substitution and proof checking.

### 24.9 Proof artifacts

A replayable `ProofArtifact` MUST contain:

- left and right semantic body hashes;
- interface and parameter correspondence;
- normalized assumptions and their IDs;
- assumption policy plus left/right contract-domain certificates;
- operation semantic IDs, versions, convention IDs, and provider content hashes;
- ordered rewrite steps with rule IDs and substitutions;
- canonical-domain equality certificate or exact matrix witness;
- phase relation and output permutation;
- ordered classical-output equality certificates or exact counterexample values;
- verifier and proof-checker versions;
- all resource limits that affect the result.

The proof checker is smaller than the search/normalization engine. External CAS output, plugin rewrites, and cached summaries are untrusted suggestions until replayed. Proof replay with a registry or convention mismatch fails closed.

---

## 25. Text Format

FHQIR has a deterministic UTF-8 textual form with LF as its canonical newline.
The complete normative lexical grammar, EBNF, exact-number representation,
generic operation format, region syntax, declaration syntax, locations,
version negotiation, opaque extension transport, recovery rules, and canonical
printing algorithm are defined in `FHQIR_TEXT_FORMAT.md`.

The canonical form deliberately uses one generic operation production:

```text
%results = dialect.operation(%operands)
    attributes {...} regions (...)
    : (operand types) -> (result types);
```

The parser recognizes structure only. The registry-resolved declarative schema
assigns meaning and validates each opcode. Consequently, adding a dialect does
not require changing parser productions, and an unknown optional operation can
be retained without pretending that it is valid or verifier-eligible.

Canonical text normalizes decimal values exactly; an optional source map keeps
the original source lexeme. It deterministically assigns local SSA/block names,
sorts top-level declarations and attributes under specified rules, preserves
operation order and non-local symbol identity, and omits comments and locations
from semantic hash views.

Canonical interchange syntax is not the default human display. The IR printer
has two explicit modes:

```text
print_readable(module)   concise qop/qfunc/apply/measure/return presentation
print_canonical(module)  fully explicit generic syntax used for round trips
```

The CLI defaults to readable mode. Readable mode keeps effects, ownership
transfer, control polarity, and result order visible, but elides schema facts
that are uniquely recoverable. Its aliases and omission rules are normative in
Section 12.1 of `FHQIR_TEXT_FORMAT.md`. It is a presentation projection, not
hash input.

`semantically_equal` ignores in-memory IDs, use-list ordering, source locations, comments, and printer-generated local names. It preserves declaration kind, public/linkage names, types, exact attributes, operation order, region structure, effects, resource contracts, semantic IDs/versions, and symbol references modulo explicitly permitted alpha-renaming. Parsed modules receive fresh internal typed IDs before validation.

The parser/printer MUST satisfy:

```text
parse(print(valid_module)) == semantically_equal(valid_module)
print(parse(text)) == canonical_text
```

Both properties are tested against every core schema in
`FHQIR_CORE_SCHEMAS.md`, not merely against hand-selected examples.

### 25.1 Versioning

The module header contains a major/minor IR version.

- Major changes may alter semantics or required structure.
- Minor changes are backward-compatible additions.
- Unknown major versions are rejected.
- Unknown optional minor features are preserved only through explicit opaque-extension containers.
- Dialect requirements independently version operation schema manifests; a
  semantic change to a qop also requires a new symbolic semantic ID.

### 25.2 Non-text serialization

A JSON debug/export format MAY be provided but is not the canonical hash representation. A binary format is deferred until the text schema stabilizes.

---

## 26. Source Mapping and Diagnostics

Every function and operation SHOULD retain its primary `SourceSpan`. Inlined or synthesized operations also carry an origin chain:

```python
@dataclass(frozen=True)
class Origin:
    primary: SourceSpan | None
    callsite: SourceSpan | None
    generated_by: str | None
    parent: Origin | None
```

`SourceMap` may additionally associate a literal-producing operation with its
original source lexeme and a value/declaration with a diagnostic display name.
These entries are lossless diagnostic metadata only: canonical semantic text,
semantic equality, `ArtifactHash`, and `BodyHash` use normalized exact values
and ignore source lexemes.

Diagnostics SHOULD report:

- primary operation/source location;
- related defining/consuming location;
- function and block names;
- stable diagnostic code;
- notes for inlining or synthesized control flow.

Synthesized pass-through branches are marked generated but point back to the source `if`.

---

## 27. Pass Infrastructure

```python
class IRPass(Protocol):
    name: str
    required_analyses: frozenset[type]
    preserved_analyses: frozenset[type]
    def run(self, module: FrozenIRModule, context: PassContext) -> PassResult: ...
```

The pass manager MUST:

- validate required preconditions;
- enforce deterministic pass order;
- invalidate stale analyses;
- apply resource/time budgets;
- optionally validate after every transforming pass in debug/test mode;
- preserve source origins through rewrites;
- never swallow diagnostics.

Initial analyses:

```text
DominanceAnalysis
UseDefAnalysis
LinearOwnershipAnalysis
EffectAnalysis
CallGraphAnalysis
ResourceFlowAnalysis
StaticArrayShapeAnalysis
SymbolDependencyAnalysis
```

Initial canonicalization passes MAY remove identity aggregate operations and normalize exact classical expressions, but optimization is not required for Phase D acceptance.

---

## 28. Python Package Layout

Recommended package structure:

```text
hyqf/
  ir/
    __init__.py
    ids.py
    types.py
    attributes.py
    value.py
    operation.py
    block.py
    region.py
    function.py
    module.py
    schema.py
    registry.py
    builder.py
    rewriter.py
    validation.py
    printer.py
    parser.py
    lowering.py
    source_map.py
    dialects/
      builtin.py
      arith.py
      quantum.py
      aggregate.py
      array.py
      scf.py
      functional.py
    analysis/
      dominance.py
      ownership.py
      effects.py
      call_graph.py
      resource_flow.py
      array_shape.py
    passes/
      manager.py
      canonicalize.py

  symbolic/
    expressions.py
    operations.py
    registry.py
    rules.py
    normalize.py
    phase.py

  verifier/
    result.py
    eligibility.py
    extract.py
    verify.py
    dv_matrix.py
```

FHQIR core modules MUST NOT import `hyqf.backend`, Qiskit, PennyLane, or concrete verifier engines.

---

## 29. Determinism, Hashing, and Caching

A frozen validated module has two distinct hashes:

```text
ArtifactHash  canonical serialized module, including public qualified names
BodyHash      alpha-canonical function semantics, excluding local/debug names and locations
```

`ArtifactHash` is used for module identity, linking, and serialization caches. `BodyHash` is used for equivalence proofs and may remain stable under consistent renaming of function parameters, block arguments, local SSA values, and paired private symbols. Renaming a public external symbol changes `ArtifactHash`; it changes `BodyHash` unless the verification query supplies an explicit symbol correspondence.

Hash inputs include:

- IR major/minor semantic version;
- canonical types and exact attributes;
- operation schema names and versions;
- function bodies and signatures;
- qop resource-flow contracts;
- referenced symbolic-semantic IDs.

Source paths, timestamps, object IDs, use-list order, and Python hash randomization MUST NOT affect either hash. The alpha-canonical traversal and treatment of recursive references MUST be versioned and deterministic.

Verifier and analysis caches MUST additionally key on body hashes, parameter correspondence, registry semantic/provider versions, convention IDs, normalized assumptions, verification mode, configuration, and resource limits.

---

## 30. Performance and Resource Limits

The object model SHOULD support modules with at least hundreds of functions and hundreds of thousands of operations without requiring dense matrices.

Engineering requirements:

- construction and validation are linear or near-linear in ordinary module size;
- use lists avoid full-module scans for local rewrites;
- dominance and call-graph analyses are cached;
- recursive nesting depth is bounded or traversed iteratively when loading untrusted text;
- parsers enforce configurable limits on file size, operation count, region depth, attribute size, and exact-number size;
- symbolic normalization has step, time, expression-size, and matrix-dimension budgets;
- budget exhaustion returns a diagnostic or `Unknown`, never a partial proof.

The repository MUST include reproducible benchmark fixtures at 1,000, 10,000, and 100,000 straight-line operations plus nested-region stress fixtures. CI records wall time, peak memory, and operation count on a documented reference environment. After the first stable baseline, validation time and memory at 10x input size may not grow by more than 15x without an approved design note, and an individual change may not regress the 100,000-operation baseline by more than 25%. Absolute release budgets are set from measured baselines rather than guessed in this specification.

---

## 31. Trust and Security Boundaries

FHQIR files and plugin-provided schemas may be untrusted.

- Parsing MUST NOT execute code.
- Attribute decoding MUST use a closed data model.
- Schema and symbolic provider IDs are data, not import strings to execute automatically.
- Executable schema/verifier providers are loaded only from an explicitly trusted host registry.
- A plugin rule cannot produce `Equivalent` unless its provider is marked trusted for proof.
- Untrusted rewrite rules may be used for exploration but their result status is at most `Unknown` without independent checking.
- External function/qop declarations require explicit trust and capability metadata.

---

## 32. Testing Strategy

### 32.1 Unit tests

- type and attribute equality/interner behavior;
- builder use-list maintenance;
- operation-schema validation;
- exact literal round trips;
- resource-flow contract validation;
- source-map propagation.

### 32.2 Golden text tests

Each input HyQF fixture has a readable `.fhqir.pretty` snapshot for review and a
canonical `.fhqir` golden file for parser round trips. Canonical output is
byte-stable; readable output is stable within a printer version and reviewed
for hidden effects or resource transfers.

### 32.3 Negative validation fixtures

Manually malformed modules cover:

- duplicate IDs;
- use before definition;
- non-dominating use;
- double linear use;
- resource leak;
- invalid branch yield;
- invalid loop backedge;
- duplicate resource successor;
- unauthorized fresh resource;
- partial static-array escape, duplicate pack position, missing pack element, and cross-region element escape;
- incorrect function return;
- effect mismatch;
- unknown schema/version.

### 32.4 Round-trip and property tests

- `parse(print(module))` semantic equality;
- randomized valid SSA construction followed by validation;
- mutation tests where one invariant is broken at a time;
- alpha-renaming invariance;
- deterministic hashes across processes;
- linear verifier never accepts a duplicated resource.

### 32.5 Symbolic-verifier tests

- structural equivalence under source renaming;
- output permutation sensitivity;
- `H;H`, `X;X`, and rotation fusion;
- exact versus global-phase mode;
- unknown qop returns `Unknown`;
- measurement/control/loop returns `Unknown`;
- exact matrix witness for small DV non-equivalence;
- proof replay and registry-version mismatch.
- exact decimal and parameter-correspondence preservation;
- classical result equality and a quantum-equal/classical-unequal counterexample;
- equivalent-contract versus explicit-intersection assumption policy;
- DV tensor order, output permutation, control polarity, and nested controls;
- controlled-target phase sensitivity: globally equivalent base gates may become non-equivalent when controlled;
- Gaussian `D/R/S/BS` composition with exact `(S, d, phase)` comparison;
- displacement phase sensitivity in exact mode and acceptance in global-phase mode;
- `CD/CR` controlled-hybrid block comparison;
- supported `JC` cancellation and an unsupported `JC` identity returning `Unknown`;
- symbolic classical branch case splitting and budget exhaustion;
- measurement-driven branches returning `Unknown(MEASUREMENT_FEEDBACK)`;
- malicious or stale proof artifacts rejected by the proof checker;
- inconsistent, unsupported, and undecidable assumptions returning reasoned `Unknown`.

### 32.6 Integration tests

Integration expectations are stage-specific:

| Fixture | Lower | Validate | Verifier expectation |
|---|---:|---:|---|
| Straight-line QFT and inverse pair | yes | yes | prove identity within budget |
| Gaussian CV normalization pair | yes | yes | prove exact/global-phase result |
| `CD/CR` hybrid pair | yes | yes | prove within controlled-hybrid budget |
| Teleportation with measurement feedback | yes | yes | `Unknown(MEASUREMENT_FEEDBACK)` |
| Shor frontend fixture | eligible subset only | emitted subset valid | no whole-program proof requirement |

No integration test may use the unqualified phrase "supports Shor"; lowering, validation, extraction, and proof are reported separately.

---

## 33. Phase D Readiness Audit

The Phase A-C semantic contract was upgraded before FHQIR lowering. The completed prerequisites and remaining boundaries are recorded here.

### 33.1 AST identity and exact literals

- every parsed AST node has a deterministic preorder `NodeId` in addition to its source span;
- floating literals retain both their exact `Decimal` value and source lexeme;
- complex literals use `ExactComplex` decimal components and retain their source lexeme;
- pretty printing remains stable and can optionally display node IDs.

### 33.2 Semantic result

- `CheckedModule` preserves its global-symbol and effect interfaces and now exposes an immutable `SemanticModel`;
- the model records expression types, symbol resolution, binding versions, stable call targets, flow summaries, and ownership facts;
- the complete symbol catalog includes globals, parameters, local declarations, rebinding versions, and synthesized bindings, so every recorded `SymbolId` is resolvable;
- `SemanticModel.validate()` rejects dangling IDs, unknown call targets, inconsistent aliases, incomplete transfer partitions, and malformed summary/array/join facts before lowering;
- lowering MUST consume these facts as authoritative instead of rerunning frontend resolution.

### 33.3 Ownership facts

- `OwnershipChecker.check` returns immutable `OwnershipFacts` while retaining existing diagnostics;
- binding versions, resource uses, call transfers, terminal inputs, return exits, and branch/loop joins are persistent;
- defined functions have fixed-point resource summaries that distinguish successor, terminal, and fresh resources across call boundaries;
- each call transfer states whether its lineage is authoritative; recursive or shape-dependent cases are explicitly incomplete rather than positionally guessed;
- resource IDs represent logical lineage versions, not physical hardware locations.

### 33.4 Control-flow outcomes

- blocks and statements have path-aware summaries for fallthrough, return, break, continue, and unreachable;
- non-void functions require return on every reachable path;
- break and continue are rejected outside loops. Loop IR and live loop exits belong to a post-verifier extension.

### 33.5 qop registry metadata

- operation signatures have qualified callable IDs, semantic versions, resource-flow contracts, and optional symbolic semantic IDs;
- standard qops expose stable symbolic IDs and validated input-to-output lineage;
- the registry rejects duplicate identities, duplicate predecessors, invalid paths, undeclared fresh outputs, and non-bijective unitary contracts.
- host-registered quantum operations require either an explicit contract or an explicit `positional` policy;
- a successor whose input and output resource kinds differ requires an explicit stable `resource_conversion_id`; unannotated kind conversion is rejected;
- source qops are formally restricted to the canonical positional policy in v0.1; non-positional ownership flow requires a host registry declaration.

### 33.6 Array shape facts

- static extents, per-element resource groups, and extraction events survive in the semantic model;
- compile-time indexed `let` updates emit atomic input/output lineage through `ArrayUpdateFact`;
- unknown-length arrays carry an explicit frontend dynamic shape fact but are rejected by core 1.0 FHQIR lowering;
- runtime-indexed quantum extraction and update remain rejected until dynamic exclusive-borrow semantics are implemented.

### 33.7 Conservative lowering boundaries

- recursive functions that carry linear values have `complete=False` resource summaries and remain rejected by FHQIR 1.0 lowering;
- a function boundary that packs multiple independently tracked static-array elements into one source `Array<T>` may have a shape-dependent incomplete summary; Phase D must lower its recorded unpack/pack facts directly or issue a documented lowering-boundary diagnostic;
- an incomplete summary and a non-authoritative transfer are never accepted as proof input by the symbolic verifier.

### 33.8 Compatibility requirement

These migrations preserve the parser/type/ownership public behavior. FHQIR work must continue to add semantic data rather than weaken diagnostics or reinterpret previously valid programs.

### 33.9 Exact-classical lowering boundary

The core schema now fixes exact arithmetic independently of host-language
operators. Before D2 is complete, the frontend must reject or explicitly lower
currently over-broad cases such as `%` on `Float`/`Complex` and non-integer
power forms that have no exact FHQIR 1.0 denotation. Mixed numeric arithmetic
must insert explicit casts. This is a type-checker tightening, not permission
for lowering to inherit Python arithmetic accidentally.

---

## 34. Implementation Plan

### D0: Semantic model prerequisite

- [x] assign stable AST node, symbol, and binding IDs;
- [x] record node types and call targets;
- [x] return ownership/branch/array facts from Phase C;
- [x] preserve exact literal lexemes;
- [x] compute transitive effect and resource-flow summaries to a fixed point;
- [x] validate the complete semantic model before exposing it to lowering.

### D1: Core IR

- IDs, types, attributes, values, operations, blocks, regions, functions, modules;
- builder, use lists, source map;
- builtin/classical/quantum schemas exactly matching `FHQIR_CORE_SCHEMAS.md`.

### D2: Straight-line lowering

- constants, symbols, arithmetic;
- allocation, qop, measurement, call, return;
- tuples and static arrays;
- deterministic printer.

### D3: Core validation

- structure, schema, type, SSA, dominance;
- linear ownership, effects, resource-flow contracts;
- negative fixtures.

### D4: Serialization

- text parser for the full `FHQIR_TEXT_FORMAT.md` EBNF;
- canonical round trip and deterministic recovery diagnostics;
- versioning and semantic hash.

### E1: Verification-eligible control and arrays

- `scf.if` with pass-through else and symbolic-classical case boundaries;
- `quantum.controlled_apply` with explicit control polarity;
- static-array unpack/pack lowering and validation;
- control and aggregate negative fixtures.

`scf.while`, `scf.for`, early loop exits, dynamic arrays, and recursive quantum calls remain extension work and do not block verifier 1.0.

### F1: Functional and semantic preparation

- symbolic function references;
- `adjoint` and coherent `controlled` operator construction;
- function effect/resource summaries.

### G1: Semantic extraction and proof kernel

- eligibility checker;
- typed operator DAG and exact scalar expressions;
- trusted semantic registry;
- normative DV, Gaussian CV, and controlled-hybrid conventions;
- replayable proof artifact and small trusted checker.

### G2: Equivalence verifier

- resource-lineage and output-permutation-aware extraction;
- symbolic-classical case splitting;
- DV, Gaussian CV, controlled-hybrid, and structural hybrid normalization;
- phase tracking and structured `Equivalent / NotEquivalent / Unknown` results.

### G3: Exact fallback

- small DV exact matrix provider;
- exact counterexample reporting;
- strict resource budgets.

### B1: Backend work after verifier acceptance

- define target capability and ABI contracts;
- implement one end-to-end emitter prototype;
- keep backend scheduling, routing, physical mapping, and vendor integration outside the FHQIR core.

No B1 task is required to declare G1-G3 complete, and B1 MUST NOT weaken FHQIR semantics to fit a backend.

---

## 35. Acceptance Criteria

The FHQIR core is complete only when all of the following are true:

1. Every currently valid straight-line Phase A-C fixture lowers to FHQIR or receives a documented, intentional lowering-boundary diagnostic.
2. Every emitted module passes all IR validation layers.
3. Invalid hand-authored IR cannot bypass linear ownership checks.
4. Alpha-renaming changes neither `BodyHash` nor verifier extraction, while public-name changes affect `ArtifactHash` as specified.
5. `let q = H(q)` creates two distinct SSA values with one ownership edge.
6. qop aliases such as `CX(q, q)` cannot be constructed as valid FHQIR.
7. Measurement returns an explicit post-measurement resource when its contract is non-destructive.
8. Static quantum arrays unpack and repack without aliases or partial escape.
9. Canonical printer output is deterministic and covered by golden files.
10. Text round-trip preserves semantic equality.
11. No backend object or executable verifier callback appears in core IR.
12. The normative text grammar round-trips every core operation and rejects extension-only types or schemas unless explicitly enabled.
13. Coherent control, symbolic classical control, and measurement feedback remain distinguishable after round trip.
14. Default readable output has golden coverage for every core operation and
    never hides terminal/fresh resource flow, control polarity, effects, or
    output permutation.

The verification-eligible control layer is complete when valid `scf.if`, coherent controlled operations, pass-through branches, and static-array unpack/pack lower, print, round-trip, and validate. Loops and dynamic arrays are not part of this milestone.

The symbolic verifier MVP is complete only when it can:

1. Prove and refute representative DV function pairs with output-order sensitivity.
2. Prove exact and global-phase Gaussian CV function pairs using symbolic `(S, d, phase)` semantics.
3. Prove bounded `CD/CR` controlled-hybrid function pairs.
4. Apply only the declared structural rules to `JC` and return `Unknown` outside them.
5. Distinguish coherent control from symbolic classical branching and measurement feedback.
6. Replay every `Equivalent` or `NotEquivalent` result through the trusted proof checker.
7. Return a stable `UnknownReason` for unsupported semantics, assumptions, recursion, loops, measurement feedback, and budget exhaustion.
8. Pass proof-mutation tests that alter one rule ID, provider hash, convention, phase, wire order, or assumption and are then rejected.

Backend emission is a later milestone and is intentionally not an acceptance criterion for the FHQIR core or equivalence verifier.

---

## 36. Deferred Extensions

The following are deliberately deferred but accommodated by the design:

- Qudit operation semantics;
- safe general dynamic quantum-array iteration;
- closures capturing quantum resources;
- recursive quantum functions;
- exception handling and asynchronous control;
- measurement-feedback and general runtime control-flow equivalence;
- `scf.while`, `scf.for`, loop invariants, and bounded model checking;
- differentiation and gradient IR;
- resource estimation dialects;
- all backend emission work, including QIR/LLVM ABI selection, scheduling, and physical mapping dialects;
- binary serialization.

Each extension must preserve the global invariants and introduce an explicit versioned schema rather than weakening validation.

---

## 37. End-to-End Example

Source:

```text
qfunc conditional(q: Qubit, enabled: Bool) -> Qubit {
    if (enabled) {
        let q = H(q);
    }
    let q = RZ(0.5, q);
    return q;
}
```

Default readable FHQIR:

```text
qfunc @example::conditional(%q: Qubit, %enabled: Bool) -> (Qubit)
    effects [control, unitary] {
  %q_after_if = if %enabled carry(%q) {
    then(%q_then) {
      %q_h = apply @std::H#1.0(%q_then);
      yield %q_h;
    }
    else(%q_else) {
      yield %q_else;
    }
  }
  %half = const 0.5 : Float;
  %q_final = apply @std::RZ#1.0(%half, %q_after_if);
  return %q_final;
}
```

Properties:

- `%q` has one parent-level consuming use: `if`;
- `%q_then` and `%q_else` are mutually exclusive path-local owners;
- both continuation paths yield exactly one `Qubit`;
- `%q_after_if` is the only live merged successor;
- the exact decimal value is preserved and canonically printed; an optional
  source-map entry retains the source spelling `0.5`;
- symbolic verification may case-split on `enabled` when it is paired as an immutable symbolic parameter and both compared functions satisfy the case-split profile; otherwise it returns a reasoned `Unknown`;
- a backend may later lower the structured `if` only if its capabilities support runtime control.

---

## 38. Design Completion and Implementation Boundary

The FHQIR 1.0 design is complete at the specification level because the
normative document set now fixes:

- the object model, type system, SSA, linear ownership, source mapping,
  resource lineage, function ABI, and freeze boundary;
- a parseable grammar and canonical serialization for every core object;
- exact schemas and validation rules for every enabled core operation;
- explicit rejection boundaries for loops, recursion with linear values,
  dynamic quantum arrays, Qudit semantics, and functional transforms;
- exact DV, Gaussian CV, bounded controlled-hybrid, and structural hybrid
  verifier semantics, including phase and wire-order conventions;
- proof/result contracts, extension/version behavior, diagnostics, resource
  budgets, tests, and staged acceptance.

"Design complete" does not mean "implemented." At this revision D0 is complete
and D1 onward remains implementation work. Reserved syntax or an object-model
slot is not a supported feature until its schema, validator, tests, and stated
consumer capability all pass their milestone. New implementation discoveries
that change semantics require a reviewed spec revision and version decision;
they must not be hidden in parser or verifier code.

There are no implicit semantic TODOs in the 1.0 core. Future choices are either
listed in Section 36 as extensions or must be rejected with a stable diagnostic
or `UnknownReason` under the contracts above.

---

## 39. Final Engineering Rule

FHQIR is the semantic firewall of HyQF. Frontend convenience syntax ends at lowering; verifier and backend assumptions begin only after independent IR validation. When a feature cannot be represented while preserving SSA, linear ownership, structured control flow, exact symbols, and explicit resource flow, the implementation must reject it or return `Unknown` rather than encode an approximation as valid FHQIR.
