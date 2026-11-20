# FHQIR 1.0 Text Format

Status: Normative design specification

Version: 1.0

Companion documents: `FHQIR_DESIGN.md`, `FHQIR_CORE_SCHEMAS.md`

This document defines the canonical, parseable text representation of FHQIR
1.0. It is normative for tokenization, parsing, printing, round trips, semantic
equality, and hash input. `FHQIR_DESIGN.md` defines the object model and
semantics; `FHQIR_CORE_SCHEMAS.md` defines the legal shape of core operations.

## 1. Conformance

A conforming 1.0 text implementation MUST provide:

- a parser from UTF-8 text to an unfrozen `IRModule`;
- a canonical printer from a validated, frozen module to UTF-8 text;
- source locations for every token and parsed declaration/operation;
- deterministic recovery diagnostics for malformed input;
- configurable limits for bytes, tokens, nesting, declarations, operations,
  string length, and exact-number digits;
- the two round-trip properties in Section 15.

The canonical form uses ASCII syntax, UTF-8 string contents, LF newlines, two
spaces per indentation level, and one final LF. A parser MAY accept CRLF and
non-canonical spacing, but the canonical printer never emits them.

## 2. Lexical Grammar

The grammar uses ISO-style EBNF. `A , B` means concatenation, `[A]` optional,
`{A}` repetition, and `A | B` choice. Literal text is quoted.

```ebnf
letter          = "A".."Z" | "a".."z" | "_" ;
digit           = "0".."9" ;
nonzero-digit   = "1".."9" ;
hex-digit       = digit | "A".."F" | "a".."f" ;

bare-id         = letter , { letter | digit } ;
dotted-id       = bare-id , { "." , bare-id } ;
symbol-name     = "@" , bare-id , { "::" , bare-id } ;
ssa-name        = "%" , ( bare-id | digit , { digit } ) ;
block-name      = "^" , ( bare-id | digit , { digit } ) ;
attr-key        = bare-id , { "." , bare-id } ;

unsigned-int    = "0" | nonzero-digit , { digit } ;
signed-int      = [ "-" ] , unsigned-int ;
version         = unsigned-int , "." , unsigned-int ;

escape          = "\\\"" | "\\\\" | "\\/" | "\\b" | "\\f"
                | "\\n" | "\\r" | "\\t"
                | "\\u" , hex-digit , hex-digit , hex-digit , hex-digit ;
string-char     = ? Unicode scalar other than quote, backslash, or control ?
                | escape ;
string          = '"' , { string-char } , '"' ;

line-comment    = "//" , { ? character other than CR or LF ? } ;
whitespace      = " " | "\t" | "\r" | "\n" | line-comment ;
```

Identifiers are ASCII and case-sensitive. Strings may contain Unicode scalar
values. Surrogate code points, invalid UTF-8, NUL, and unescaped control
characters are rejected. JSON escaping rules are used; the canonical printer
escapes quote, backslash, and control characters and otherwise emits UTF-8.

`@a::b` is a two-component qualified symbol. `@a.b` is invalid syntax because
a `bare-id` cannot contain a dot. Semantic registry IDs such
as `"hyqf.std.h.v1"` are strings, not symbol names.

Comments are discarded after their spans are recorded. Nested block comments
do not exist in 1.0. Tokens are maximally munching, so `::` is one token.

## 3. Reserved Words

The following words are reserved in declaration and type positions:

```text
fhq.module  fhq.requires  fhq.symbol  fhq.qop  fhq.extern  fhq.func
fhq.opaque_decl  version  optional  attributes  effects  flow
semantics  conversion  constraint  regions  loc  visibility  public  private
payload  quantum  argument  result
parameter  qop  function  opaque
successor  fresh  terminal  true  false  dynamic
Bool  Bit  Int  UInt  Float  Complex  Qubit  Qumode  Qudit
Tuple  Array  Function  ControlToken  ProofToken  Opaque
```

Operation names and attribute keys use `dotted-id`. Future keywords cannot
invalidate an already qualified `dotted-id` or `symbol-name`.

## 4. Compilation Unit

```ebnf
module          = "fhq.module" , symbol-name , "version" , string ,
                  [ attribute-dict ] , "{" ,
                  { requirement | declaration } , "}" ;

requirement     = "fhq.requires" , string , "version" , string ,
                  [ "optional" ] , ";" ;

declaration     = symbol-decl | qop-decl | extern-decl | function-decl
                | opaque-decl ;
```

The module name MUST contain exactly one component. Its version string MUST
parse as `version` and equal `1.0` for this specification. The following
dialects are mandatory for any module using their operations:

```text
builtin  arith  logic  bit  cast  complex  aggregate  array
quantum  func  scf  cf  fhq
```

Each used dialect has exactly one `fhq.requires` entry. A core implementation
knows the schema manifest associated with each required dialect version. This
manifest fixes every operation schema version, so per-operation version tags
are unnecessary. Duplicate or conflicting requirements are errors.

An unknown required dialect is a load error. An unknown optional dialect may be
retained for lossless transport, but the module is not core-valid and cannot be
frozen for verification until a trusted schema provider is installed.

A separate `print_transport` API may canonicalize the known envelope of such a
parse-only module while preserving opaque payload bytes and generic unknown
operations. Its output is not the validated canonical artifact view and cannot
be used as an `ArtifactHash` or proof input.

All top-level declaration names are unique across declaration kinds within a
module. `visibility public` contributes a linkage identity and is never
implicitly alpha-renamed. `visibility private` permits explicit paired
alpha-renaming only in body hashing or a verification query; it does not permit
two same-named declarations in one module.

Every declaration name has at least two components. Source-owned declarations
use the module name as their first component, while standard or linked external
declarations use their owning namespace. The module name itself has exactly one
component.

## 5. Declarations

### 5.1 Symbols and constraints

```ebnf
symbol-decl     = "fhq.symbol" , symbol-name , visibility , ":" , classical-type ,
                  [ attribute-dict ] , [ location ] ,
                  ( ";" | "constraint" , region ) ;
```

A symbol is an immutable, free classical parameter. Its name is fully
qualified. A constraint region has no block arguments, may contain only pure
classical operations and `symbol.ref`, and must terminate with
`fhq.constraint_yield` carrying one `Bool`. Symbol constraints may reference
symbols in the same module regardless of declaration order. Their dependency
graph MUST be acyclic. Quantum-typed symbols are invalid.

Example:

```text
fhq.symbol @demo::theta visibility public : Float constraint {
  ^bb0:
    %0 = symbol.ref() attributes {symbol = symbol<parameter, @demo::theta>}
        : () -> (Float);
    %1 = builtin.constant() attributes {value = decimal<"0e0">}
        : () -> (Float);
    %2 = arith.ge(%0, %1) : (Float, Float) -> (Bool);
    fhq.constraint_yield(%2) : (Bool) -> ();
}
```

### 5.2 Qop declarations

```ebnf
qop-decl       = "fhq.qop" , symbol-name , visibility , ":" , function-signature ,
                  "effects" , effect-list ,
                  "flow" , flow-body ,
                  [ "semantics" , string ] ,
                  [ "conversion" , string ] ,
                  "version" , string ,
                  [ attribute-dict ] , [ location ] , ";" ;

effect-list     = "[" , [ bare-id , { "," , bare-id } ] , "]" ;
visibility      = "visibility" , ( "public" | "private" ) ;
flow-body       = "{" , { flow-clause } , "}" ;
flow-clause     = result-path , "=" , "successor" , "(" , argument-path , ")" , ";"
                | result-path , "=" , "fresh" , "(" , string , ")" , ";"
                | "terminal" , argument-path , ";" ;
argument-path   = "argument" , index-path ;
result-path     = "result" , index-path ;
index-path      = "[" , unsigned-int , "]" , { "[" , unsigned-int , "]" } ;
```

Paths are type-directed. The first index chooses a parameter or result; later
indices descend through `Tuple` or statically sized `Array` types. Every
quantum input and output leaf occurs exactly once in the flow body. Inputs used
by `successor` MUST NOT also be `terminal`. Clause order has no meaning and is
canonicalized by result path followed by terminal input path.

`semantics` names a stable symbolic semantic ID. `conversion` is mandatory
when a successor changes resource kind. A declaration does not install
executable code or establish trust.

Example:

```text
fhq.qop @std::CX visibility public : (Qubit, Qubit) -> (Qubit, Qubit)
    effects [unitary]
    flow {
      result[0] = successor(argument[0]);
      result[1] = successor(argument[1]);
    }
    semantics "hyqf.std.cx.v1"
    version "1.0";
```

### 5.3 External functions

```ebnf
extern-decl     = "fhq.extern" , symbol-name , visibility , ":" , function-signature ,
                  "effects" , effect-list ,
                  "flow" , flow-body ,
                  [ "semantics" , string ] ,
                  [ "conversion" , string ] ,
                  "version" , string ,
                  [ attribute-dict ] , [ location ] , ";" ;
```

An external declaration uses the same complete resource-flow requirements as a
qop. The host must separately resolve its trust and implementation. `semantics`
may reference a trusted function semantic summary, but a serialized declaration
cannot declare itself trusted.

### 5.4 Defined functions

```ebnf
function-decl   = "fhq.func" , symbol-name , visibility ,
                  "(" , [ parameter-list ] , ")" ,
                  "->" , result-type-list ,
                  "effects" , effect-list ,
                  [ attribute-dict ] , [ location ] , region ;
parameter-list  = parameter , { "," , parameter } ;
parameter       = ssa-name , ":" , type ;
result-type-list= "(" , [ type-list ] , ")" ;
function-signature
                = "(" , [ type-list ] , ")" , "->" , result-type-list ;
type-list       = type , { "," , type } ;
```

Function parameters are the entry block arguments of the function region and
are not repeated on the `^bb0` label. A function has exactly one region and one
entry block in core 1.0. Its declared effects are checked against its reachable
body and transitive callees.

### 5.5 Opaque declarations

```ebnf
opaque-decl     = "fhq.opaque_decl" , string , symbol-name , visibility ,
                  "version" , string , "payload" , string ,
                  [ attribute-dict ] , [ location ] , ";" ;
```

The first string is a declaration-kind ID. The payload is canonical unpadded
base64url. Opaque declarations can be parsed, printed, and artifact-hashed, but
are never core-valid, verifier-eligible, or executable without a trusted
extension schema. They cannot define SSA values or resource flow.

## 6. Types

```ebnf
type            = classical-type | quantum-type | aggregate-type
                | function-type | internal-type | opaque-type ;
classical-type  = "Bool" | "Bit" | "Int" | "UInt" | "Float" | "Complex" ;
quantum-type    = "Qubit" | "Qumode" | "Qudit" , "<" , unsigned-int , ">" ;
aggregate-type  = "Tuple" , "<" , [ type-list ] , ">"
                | "Array" , "<" , type , "," , extent , ">" ;
extent          = unsigned-int | "dynamic" | symbol-name ;
function-type   = "Function" , "<" , function-signature ,
                  [ "," , "quantum" ] , ">" ;
internal-type   = "ControlToken" | "ProofToken" ;
opaque-type     = "Opaque" , "<" , string , "," , string ,
                  { "," , attribute } , ">" ;
```

`Void` is not an IR type. Zero results are written `()`. Empty tuple is
`Tuple<>` and is distinct from zero results. `Qudit`, symbolic or dynamic
quantum-array extents, `Function`, internal types, and `Opaque` are reserved or
profile-restricted as stated in `FHQIR_DESIGN.md`. A parser preserves them; the
core 1.0 validator rejects uses not enabled by the module feature profile.

A syntactically retained `Qudit<d>` still requires `d >= 2`. Types are finite,
acyclic trees bounded by the configured nesting limit. An `Opaque` dialect/name
pair is nonempty and its parameters are closed attributes, never executable
host objects.

An integer array extent is bounded by the configured maximum and is part of
the type. Classical arrays permit extent zero. A quantum-containing static
array requires extent at least one, avoiding a linear aggregate with no
resource leaves. A symbol extent must resolve to an immutable `UInt` symbol
with a positive constraint; it is not legal for quantum arrays in core 1.0.

## 7. Attributes

```ebnf
attribute-dict  = "attributes" , "{" ,
                  [ attr-entry , { "," , attr-entry } ] , "}" ;
attr-entry      = attr-key , "=" , attribute ;

attribute       = "true" | "false"
                | "integer" , "<" , signed-int , ">"
                | "decimal" , "<" , string , ">"
                | "rational" , "<" , signed-int , "," , unsigned-int , ">"
                | "complex" , "<" , exact-real , "," , exact-real , ">"
                | "string" , "<" , string , ">"
                | "type" , "<" , type , ">"
                | "symbol" , "<" , symbol-ref-kind , "," , symbol-name ,
                  [ "," , string ] , ">"
                | "enum" , "<" , bare-id , "," , bare-id , ">"
                | array-attr | dict-attr | opaque-attr ;
exact-real      = "integer" , "<" , signed-int , ">"
                | "decimal" , "<" , string , ">"
                | "rational" , "<" , signed-int , "," , unsigned-int , ">" ;
array-attr      = "[" , [ attribute , { "," , attribute } ] , "]" ;
dict-attr       = "{" , [ attr-entry , { "," , attr-entry } ] , "}" ;
opaque-attr     = "opaque" , "<" , string , "," , string , "," , string , ">" ;
symbol-ref-kind = "parameter" | "qop" | "function" | "opaque" ;
```

Attribute dictionaries cannot contain duplicate keys. Array attributes must
be homogeneous; the element attribute kind is inferred from the first element
and an empty array requires schema context. An `opaque` payload is canonical
unpadded base64url and is rejected by core validation unless its owner schema
explicitly permits that extension.

A `symbol` attribute records declaration kind as well as qualified name.
`parameter` references omit a version; qop and external-function references
include their declared version; defined-function references omit a version in
1.0 because the enclosing module artifact identifies the body. The recorded
kind and version must match the resolved declaration exactly.

Exact numeric canonicalization is:

- `integer<n>` has no leading plus or zeroes, except `0`;
- `rational<p,q>` has `q > 0`, `gcd(abs(p), q) = 1`, and zero is `0,1`;
- a decimal string is `"ceN"`, where `c` is a canonical signed integer, `N` is
  a canonical signed integer, and nonzero `c` is not divisible by ten;
- the decimal value is `c * 10^N`; zero is exactly `"0e0"`;
- complex values contain two canonical exact-real attributes.

Thus source `0.500`, `.5`, and `5e-1` have one semantic representation:
`decimal<"5e-1">`. The original source lexeme may be retained in source-map
metadata, but it is not part of semantic equality or a body hash.

## 8. Operations and Regions

All operations use one generic grammar. The parser does not special-case core
opcodes.

```ebnf
operation       = [ result-list , "=" ] , dotted-id ,
                  "(" , [ operand-list ] , ")" ,
                  [ attribute-dict ] , [ region-list ] ,
                  ":" , function-signature , [ location ] , ";" ;
result-list     = ssa-name , { "," , ssa-name } ;
operand-list    = ssa-name , { "," , ssa-name } ;
region-list     = "regions" , "(" , region , { "," , region } , ")" ;
region          = "{" , block , "}" ;
block           = block-name , [ "(" , block-arg-list , ")" ] , ":" ,
                  { operation } ;
block-arg-list  = block-arg , { "," , block-arg } ;
block-arg       = ssa-name , ":" , type ;
location        = "loc" , "(" , string , "," , unsigned-int , "," ,
                  unsigned-int , "," , unsigned-int , "," ,
                  unsigned-int , ")" ;
```

The signature after the colon is mandatory and gives all operand and result
types in order. Its arities MUST match textual operands/results. A zero-result
operation has no result assignment and ends its signature in `-> ()`.

Result names are definitions. Operand names are uses resolved in the current
block or a dominating parent scope. Block arguments are definitions. Names may
be reused in disjoint regions in input text, but canonical printing uses unique
numeric names throughout each function.

A region-bearing operation owns its regions. A core region has one mandatory
block label. Region values cannot escape except as operands of the schema's
terminator. Linear values from an outer scope cannot be captured directly;
they must be parent-operation operands transferred to corresponding region
block arguments.

Locations are one-based, half-open source ranges `(start_line, start_column,
end_line, end_column)`. End positions may equal start positions. Paths are
normalized UTF-8 strings, not resolved against the host filesystem. Locations
are diagnostics only.

## 9. Generic Control Example

```text
%3 = scf.if(%1, %0) regions (
  {
    ^bb1(%4: Qubit):
      %5 = quantum.apply(%4)
          attributes {callee = symbol<qop, @std::H, "1.0">}
          : (Qubit) -> (Qubit);
      scf.yield(%5) : (Qubit) -> ();
  },
  {
    ^bb2(%6: Qubit):
      scf.yield(%6) : (Qubit) -> ();
  }
) : (Bool, Qubit) -> (Qubit);
```

The first `scf.if` operand is the condition. Remaining operands are carried
values. Region argument lists correspond exactly to carried values. This is a
classical branch and is distinct from `quantum.controlled_apply`.

## 10. Coherent-Control Example

```text
%2, %3 = quantum.controlled_apply(%0, %1)
    attributes {
      callee = symbol<qop, @std::X, "1.0">,
      control_count = integer<1>,
      control_values = [integer<1>]
    }
    : (Qubit, Qubit) -> (Qubit, Qubit);
```

Control successors precede base-operation results. The first
`control_count` operands are controls; remaining operands are exactly the base
qop operands. The result list has one successor per control followed by the
base qop results.

## 11. Complete Module Example

```text
fhq.module @demo version "1.0" {
  fhq.requires "builtin" version "1.0";
  fhq.requires "func" version "1.0";
  fhq.requires "quantum" version "1.0";

fhq.qop @std::H visibility public : (Qubit) -> (Qubit)
      effects [unitary]
      flow {
        result[0] = successor(argument[0]);
      }
      semantics "hyqf.std.h.v1"
      version "1.0";

  fhq.func @demo::twice visibility public (%0: Qubit) -> (Qubit)
      effects [unitary] {
    ^bb0:
      %1 = quantum.apply(%0) attributes {callee = symbol<qop, @std::H, "1.0">}
          : (Qubit) -> (Qubit);
      %2 = quantum.apply(%1) attributes {callee = symbol<qop, @std::H, "1.0">}
          : (Qubit) -> (Qubit);
      func.return(%2) : (Qubit) -> ();
  }
}
```

## 12. Canonical Printing

The canonical printer MUST apply all rules below.

1. Emit declarations in groups: requirements, symbols, qops, externs, defined
   functions, opaque declarations. Sort within each group by canonical name;
   preserve operation order inside regions.
2. Emit required dialect entries actually used by the module. Do not emit an
   unused core dialect requirement. Preserve used optional requirements.
3. Within each region-bearing declaration, number function parameters first
   (none for a symbol constraint), then operation results and nested block
   arguments in preorder dominance traversal as `%0`, `%1`, and so on.
4. Number blocks independently within the same declaration traversal as
   `^bb0`, `^bb1`, and so on.
5. Sort attribute keys by Unicode code-point order; keys are ASCII in 1.0.
6. Sort effects by this fixed order: `allocation`, `measurement`, `terminal`,
   `control`, `unitary`, `pure`. `pure` is printed only when it is the sole
   effect.
7. Print flow clauses by result path; print terminal clauses afterward by
   argument path. Array/tuple path indices use unsigned canonical integers.
8. Print exact numbers in the canonical forms from Section 7.
9. Use no trailing commas. Use a semicolon on declarations and operations that
   require one. Use two-space indentation and one blank line between top-level
   declarations, except adjacent requirements.
10. Canonical semantic output omits locations and comments. Diagnostic output
    may emit locations but is not hash input.

The printer does not preserve input SSA names, block names, indentation,
comments, declaration order, numeric spelling, or attribute order. Source-level
spelling needed by diagnostics belongs in `SourceMap`, not semantic IR.

### 12.1 Readable presentation form

Canonical text is intentionally explicit, but it is not the default form shown
to a person. A conforming implementation also provides
`print_readable(module)`. The CLI's ordinary `fhq ir`/debug output uses this
form; `print_canonical(module)` or `--canonical` is used for serialization,
hashing, golden round trips, and interchange.

Readable output is a deterministic projection of a validated module, but is
not hash input and is not required to round-trip through the canonical parser.
It may omit facts that the validator can recover uniquely from declarations and
schemas. It MUST NOT omit semantically surprising facts such as terminal
consumption, fresh resources, control polarity, output permutation, effects,
or an unresolved semantic provider.

The standard readable aliases are:

| Canonical construct | Readable form |
|---|---|
| `fhq.module` | `module` |
| quantum-signature `fhq.func` | `qfunc` |
| classical-only `fhq.func` | `func` |
| `fhq.qop` | `qop` |
| `quantum.apply` plus `callee` | `apply @callee#version(args)` |
| `quantum.measure` plus `callee` | `measure @callee#version(args)` |
| `quantum.controlled_apply` | `controlled[bits] @callee#version(controls ; args)` |
| `quantum.discard` | `discard values` |
| `func.call` plus `callee` | `call @callee#version(args)` |
| `func.return` | `return values` |
| `scf.yield` | `yield values` |
| `scf.if` | `if condition carry(values) { then(args) {...} else(args) {...} }` |
| `builtin.constant` | `const value : Type` |

Other operations keep their opcode but omit a fully inferable operation type
signature, for example `%sum = arith.add(%left, %right);`. If a result type or
variadic partition is not uniquely inferable, the readable printer includes a
compact `: Type` or `: (types) -> (types)` annotation.

Readable `if` always prints both branches and explicit carried values. Branch
argument names appear on `then(...)` and `else(...)`, so mutually exclusive
ownership versions remain visible even though generic region syntax is hidden.

Readable qop declarations assign diagnostic names to parameters and results so
resource flow can be read without integer paths:

```text
qop @source::discard(%q: Qubit) -> ()
    effects [measurement, terminal]
    flow { consume %q; }
```

The aliases expand as follows:

```text
consume %q             terminal argument[path-of(%q)]
%out succeeds %in      result[path-of(%out)] = successor(argument[path-of(%in)])
%out fresh "class"     result[path-of(%out)] = fresh("class")
```

Names come from source-map diagnostic names when they are unique; otherwise the
printer uses `%q0`, `%m0`, `%v0`, and so on. They are presentation labels, not
resource identities. Readable output includes a short header such as
`// inferred: effects [measurement, terminal]` when a displayed fact was added
by IR analysis rather than written explicitly in source.

For the discard example, default output is:

```text
module @example version "1.0" {
  qop @source::discard(%q: Qubit) -> ()
      effects [measurement, terminal]
      flow { consume %q; }

  qfunc @example::valid(%q: Qubit) -> ()
      effects [measurement, terminal] {
    measure @source::discard#1.0(%q);
    return;
  }
}
```

This projection is intentionally close to HyQF while retaining SSA names,
explicit effects, and ownership flow. It must never be mistaken for the source
program: rebinding has already become SSA and inferred facts may be visible.

## 13. Parsing and Recovery

Parsing has three stages: UTF-8 decoding, tokenization, then recursive-descent
declaration/operation parsing. Schema validation is a later stage. Therefore an
unknown dotted opcode with syntactically valid operands, regions, attributes,
and signature is parseable even when it is not validatable.

Recovery rules are deterministic:

- at module scope, synchronize at `;`, `fhq.symbol`, `fhq.qop`, `fhq.extern`,
  `fhq.func`, `fhq.opaque_decl`, or the module-closing `}`;
- in a block, synchronize at `;`, a block/region-closing `}`, or a token that
  can begin an operation;
- inside an attribute dictionary, synchronize at `,` or `}`;
- inside a type/signature, synchronize at `,`, `>`, `)`, `->`, or `;`;
- an unterminated string consumes no following declaration after a newline and
  produces one primary diagnostic;
- recovery nodes are poison objects and make the module non-freezable,
  non-serializable, non-hashable, and non-verifiable.

Diagnostics use stable codes and include the unexpected token, expected token
set, source range, and enclosing declaration or operation when known. The
parser MUST make progress after every diagnostic.

## 14. Version and Extension Rules

The module version controls core syntax and semantics. Dialect requirements
control operation schema manifests.

- An unknown module major version is rejected before declarations are decoded.
- A newer minor version is accepted only if every new construct is contained
  in an optional requirement, opaque declaration, opaque type/attribute, or an
  unknown generic operation whose text can be retained losslessly.
- A required unknown schema prevents full validation.
- Optional unknown data can be retained and byte-digested for transport, but a
  core `ArtifactHash`, `BodyHash`, or proof is not produced until the required
  schemas are installed and the module fully validates.
- Extension schemas may add operations and declared attributes. They may not
  reinterpret a core opcode, core type, core attribute, resource path, or
  canonical numeric value.
- A semantic change requires a new major operation/dialect version or a new
  qop `semantics` ID.

## 15. Equality and Round Trips

For every validated, frozen module `m`:

```text
semantically_equal(parse(print(m)), m) = true
print(parse(print(m))) = print(m)
```

For every syntactically valid, non-canonical text `t` whose required schemas
are available:

```text
print(parse(t)) = canonicalize(t)
```

Semantic equality ignores:

- internal typed IDs;
- parser-assigned and printer-assigned SSA/block names;
- use-list order;
- comments, whitespace, and source locations;
- original numeric lexemes and diagnostic names.

It preserves:

- module version and used required dialect versions;
- declaration kind, visibility, qualified linkage names, and signatures;
- exact normalized attributes, effects, qop resource flow, and semantic IDs;
- operation order, operands by use-def identity, results, regions, and types;
- called symbols and all non-local symbol identities;
- opaque payload bytes.

Alpha-renaming applies only to local SSA values, block labels, and explicitly
paired private symbols in a verification query. Public names and qop semantic
IDs are never alpha-renamed implicitly.

## 16. Hash Views

The serializer exposes two explicit views:

```text
artifact view  canonical module text without comments or locations
body view      canonical alpha-normalized function semantic projection
```

`ArtifactHash` hashes the UTF-8 artifact view with a domain-separated hash
prefix containing `FHQIR`, module major/minor version, and hash algorithm
version. `BodyHash` is not a substring hash: it is produced by traversing the
validated function, its referenced declarations, exact assumptions, schemas,
resource contracts, and semantic IDs according to the body projection in
`FHQIR_DESIGN.md`.

Neither hash includes source paths, source lexemes, timestamps, object IDs,
host registry object identity, Python hash values, or installed provider code.
Provider content hashes are separate proof/cache keys.

## 17. Required Text Fixtures

A conforming parser/printer test suite includes at least:

- every primitive, aggregate, function, internal, reserved, and opaque type;
- every exact attribute kind and numeric normalization edge;
- empty and nested regions, multiple results, zero results, and zero operands;
- nested `scf.if` with explicit carried resources;
- every resource-flow clause, nested tuple/array paths, and invalid duplicates;
- Unicode strings, every escape, CRLF input, comments, and final-LF handling;
- duplicate attributes, symbols, requirements, SSA names, and block names;
- malformed strings, versions, paths, types, locations, and region delimiters;
- unsupported required and preserved optional dialects;
- canonical idempotence and cross-process byte stability;
- parser depth, token, operation, string, and exact-number limits.

Golden files MUST state whether they are parse-only, core-valid, verifier-
eligible, or intentionally invalid. A parse-only opaque fixture must never be
mistaken for a valid executable or provable module.
