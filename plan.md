# DTools Plan

A single project.yaml represents an entire reverse engineering project.

```mermaid
classDiagram
class Project {
  name: str
  base_dir: str
}
class Unit {
  source: str
  type: str
  type_config: obj
}
class Enum {
  type: enum | flags
  size: int
  values: dict[int, str]
}
class Struct {
  name: str
}
class Field {
  name: str
  type: str
}
class Annotation {
  position: addr
  scope: ?str
  label: ?str
  type: ?str | TypeSpec
  comment: ?str
}
class TypeSpec {
  name: str
  type: str
  count: ?int
  terminator: ?int
  wrap_at: ?int
  sub_type: ?str | TypeSpec
}
Project --> Unit : has many
Project --> Enum : has many
Project --> Struct : has many
Struct --> Field : has many
Unit --> Annotation : has many
TypeSpec ..> TypeSpec : sub_type
```

## Unit Type
### NES
```
unit_config: {
  banks: dict[str, {
    count: int
    size: int
    ram: bool
    default_mount: ?int
    mounts: ?dict[str, int]
  }]
}
```

### DOS
```
unit_config: {
  load_segment: int
}
```
