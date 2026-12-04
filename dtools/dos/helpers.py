from typing import cast

import capstone


def get_access(a: int):
    if a == capstone.CS_AC_READ_WRITE:
        return "rw"
    elif a == capstone.CS_AC_READ:
        return "r"
    elif a == capstone.CS_AC_WRITE:
        return "w"
    return "n"


X86_GRP = {
    getattr(capstone.x86_const, k): k[8:]
    for k in dir(capstone.x86_const)
    if k.startswith("X86_GRP_")
}


def get_groups(g: list[int]):
    if len(g) == 0:
        return "(none)"
    return ",".join([X86_GRP.get(n, str(n)) for n in g])


X86_REG = {
    getattr(capstone.x86_const, k): k[8:]
    for k in dir(capstone.x86_const)
    if k.startswith("X86_REG_")
}


def get_reg(r: int):
    return X86_REG[r]


def debug_instruction(insn: capstone.CsInsn):
    print(insn)
    print(f"  groups: {get_groups(insn.groups)}")
    for oi, o in enumerate(cast(list[capstone.x86.X86Op], insn.operands)):
        if o.type == capstone.CS_OP_INVALID:
            dd = "???"
        elif o.type == capstone.CS_OP_REG:
            dd = f"reg={get_reg(o.reg)}"
        elif o.type == capstone.CS_OP_IMM:
            dd = f"imm={o.imm:x}"
        elif o.type == capstone.CS_OP_MEM:
            dd = f"mem={get_reg(o.mem.segment)}:[{get_reg(o.mem.base)}*{o.mem.scale} + {get_reg(o.mem.index)} + {o.mem.disp}]"
        else:
            dd = f"type={o.type}"
        print(f"  operand {oi}: size={o.size} access={get_access(o.access)} {dd}")
