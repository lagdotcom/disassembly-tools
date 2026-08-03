from dtools.context import DisassemblerContext


def disassemble_op(ctx: DisassemblerContext, pc: int) -> tuple[int, str, str]:
    instruction = ctx.mpu.ByteAt(pc)
    asm, addressing = ctx.mpu.disassemble[instruction]
    operands = ""

    if addressing == "acc":
        operands = "A"
        size = 1

    elif addressing == "abs":
        address = ctx.mpu.WordAt(pc + 1)
        ctx.add_auto_label(address)

        operands = ctx.parser.label_for(address, "$" + ctx.mpu.ADDR_FORMAT % address)
        size = 3

    elif addressing == "abx":
        address = ctx.mpu.WordAt(pc + 1)
        ctx.add_auto_label(address)

        label = ctx.parser.label_for(address, "$" + ctx.mpu.ADDR_FORMAT % address)
        operands = "%s,X" % label
        size = 3

    elif addressing == "aby":
        address = ctx.mpu.WordAt(pc + 1)
        ctx.add_auto_label(address)

        label = ctx.parser.label_for(address, "$" + ctx.mpu.ADDR_FORMAT % address)
        operands = "%s,Y" % label
        size = 3

    elif addressing == "imm":
        byte = ctx.mpu.ByteAt(pc + 1)
        annotation = ctx.get_type_annotation(pc + 1)
        if annotation:
            operands = f"{ctx.get_immediate(annotation, pc + 1)}"
        else:
            operands = "#$" + ctx.mpu.BYTE_FORMAT % byte
        size = 2

    elif addressing == "imp":
        size = 1

    elif addressing == "ind":
        address = ctx.mpu.WordAt(pc + 1)
        ctx.add_auto_label(address)

        label = ctx.parser.label_for(address, "$" + ctx.mpu.ADDR_FORMAT % address)
        operands = "(%s)" % label
        size = 3

    elif addressing == "iny":
        zp_address = ctx.mpu.ByteAt(pc + 1)
        label = ctx.parser.label_for(zp_address, "$" + ctx.mpu.BYTE_FORMAT % zp_address)
        operands = "(%s),Y" % label
        size = 2

    elif addressing == "inx":
        zp_address = ctx.mpu.ByteAt(pc + 1)
        label = ctx.parser.label_for(zp_address, "$" + ctx.mpu.BYTE_FORMAT % zp_address)
        operands = "(%s,X)" % label
        size = 2

    elif addressing == "iax":
        address = ctx.mpu.WordAt(pc + 1)
        ctx.add_auto_label(address)

        label = ctx.parser.label_for(address, "$" + ctx.mpu.ADDR_FORMAT % address)
        operands = "(%s,X)" % label
        size = 3

    elif addressing == "rel":
        opv = ctx.mpu.ByteAt(pc + 1)
        target = pc + 2
        if opv & (1 << (ctx.mpu.BYTE_WIDTH - 1)):
            target -= (opv ^ ctx.mpu.byteMask) + 1
        else:
            target += opv
        target &= ctx.mpu.addrMask
        ctx.add_auto_label(target)

        label = ctx.parser.label_for(target, "$" + ctx.mpu.ADDR_FORMAT % target)
        operands = "" + label
        size = 2

    elif addressing == "zpi":
        zp_address = ctx.mpu.ByteAt(pc + 1)
        label = ctx.parser.label_for(zp_address, "$" + ctx.mpu.BYTE_FORMAT % zp_address)
        operands = "(%s)" % label
        size = 2

    elif addressing == "zpg":
        zp_address = ctx.mpu.ByteAt(pc + 1)
        label = ctx.parser.label_for(zp_address, "$" + ctx.mpu.BYTE_FORMAT % zp_address)
        operands = "%s" % label
        size = 2

    elif addressing == "zpx":
        zp_address = ctx.mpu.ByteAt(pc + 1)
        label = ctx.parser.label_for(zp_address, "$" + ctx.mpu.BYTE_FORMAT % zp_address)
        operands = "%s,X" % label
        size = 2

    elif addressing == "zpy":
        zp_address = ctx.mpu.ByteAt(pc + 1)
        label = ctx.parser.label_for(zp_address, "$" + ctx.mpu.BYTE_FORMAT % zp_address)
        operands = "%s,Y" % label
        size = 2

    else:
        raise NotImplementedError("Addressing mode: %r" % addressing)

    return size, asm, operands
