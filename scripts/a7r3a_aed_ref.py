#!/usr/bin/env python3
"""A7R3A AED 的 C+ 数值参考（基于公共 ZIMA PE 标志语义）。

范围：
- E：150 个 int16 输入 × 若干行 int16 权重（record18，152 列步长时已取前 150 列）。
- F：15 个 int16 hidden × 25 行 int16 权重（record19，每行 16 列，第 15 列 padding）。
- D：每个 core 的 25 通道 × 9 个有效门控结果；每通道原始 12 个位置，跳过 pos%4==3。
- G：unit0 G0/G1 已验证的两行点积（1350 个有效特征，权重行步长 1352）。
  2026-12-28 相机实测 P0/P1/P2 后将正 q 分支舍入由 -0x400 更正为
  +0x400；旧证据来自主机 PE 仿真器 C+ 对拍，不是硅上测量。

这些是 C+（主机实测等价模型）公式；D 的符号比较/选择极性仍属于“硅上待判”
的 ±1 LSB 风险项，详见 A7R3A-AED-T4a-数值参考-20261227.md。
"""
from __future__ import annotations

import math

import numpy as np

M32 = 0xFFFFFFFF


def u32(x: int) -> int:
    return x & M32


def s16(x: int) -> int:
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x


def wrap32(x: int) -> int:
    x &= M32
    return x - 0x100000000 if x & 0x80000000 else x


def clamp_s16(x: int) -> int:
    return max(-32768, min(32767, x))


_F32 = np.float32


def _f32_bits(bits: int) -> np.float32:
    return _F32(np.frombuffer(int(bits).to_bytes(4, "little"), dtype="<f4")[0])


# 这组常数直接从 sample 0x538044ec..0x53804548 的标量循环取得。
_SIG_SCALE = _f32_bits(0x34800000)   # 2^-22
_SIG_LOG2E = _f32_bits(0x3FB8AA3B)
_SIG_LN2 = _f32_bits(0x3F317218)
_SIG_C12 = _f32_bits(0x3C5757D6)     # 0.013143500313162804
_SIG_C13 = _f32_bits(0x3E2CC9E4)     # 0.16873890161514282
_SIG_C14 = _f32_bits(0x3D1647E3)     # 0.036689650267362595
_SIG_C0 = _f32_bits(0x3EFFD95A)      # 0.49970513582229614
_SIG_UPPER = _f32_bits(0x3DFFFF00)   # 0.12499809265136719
_SIG_Q19 = _F32(524288.0)


def sigmoid_gate_q19(x_s32: int) -> int:
    """unit0 标量 sigmoid 的逐位 float32 复刻，返回 int16/uint16 gate。

    算法是 exp(z) 的 n=floor(z*log2(e)) 分段与五次多项式：

        exp(r) ~= 1 + r + c*r^2 + a*r^3 + d*r^4 + b*r^5

    其中 c=0.4997051358, a=0.1687389016, d=0.0366896503,
    b=0.0131435003；所有乘加按 DSP 的 float32 顺序逐步舍入。最后
    clamp(1/(1+exp(z)), 0, 0x3dffff00) 再乘 2^19 并截断。
    """
    xf = _F32(x_s32)
    z = _F32(_F32(0.0) - _F32(xf * _SIG_SCALE))
    t = _F32(z * _SIG_LOG2E)
    if float(t) >= 0.0:
        n = int(math.floor(float(t)))
    else:
        trunc = int(float(t))
        n = trunc if _F32(trunc) == t else trunc - 1
    r = _F32(z - _F32(_F32(n) * _SIG_LN2))
    r2 = _F32(r * r)
    p1 = _F32(_F32(_F32(_F32(r2 * _SIG_C12) + _SIG_C13) * r2) + _F32(1.0))
    p1 = _F32(p1 * r)
    p2 = _F32(_F32(_F32(r2 * _SIG_C14) + _SIG_C0) * r2)
    base = _F32(_F32(p1 + p2) + _F32(1.0))
    if n > 127:
        return 0
    if n < -126:
        return 65535
    exp_value = _F32(base * _F32(math.ldexp(1.0, n)))
    sigmoid = _F32(_F32(1.0) / _F32(exp_value + _F32(1.0)))
    if sigmoid > _SIG_UPPER:
        sigmoid = _SIG_UPPER
    if sigmoid < _F32(0.0):
        sigmoid = _F32(0.0)
    return int(_F32(sigmoid * _SIG_Q19))


def _dot_s32(a, b, n: int) -> int:
    """逐项累加并每次按 signed32 回绕，等价于 PE 的 mul+add 链。"""
    total = 0
    for i in range(n):
        total = wrap32(total + s16(a[i]) * s16(b[i]))
    return total


def e_row(weight_row, x150) -> int:
    """E 阶段一行：右移 12、加 0x800 后 ReLU，再钳到 int16。仅前 150 列参与。"""
    if len(x150) != 150:
        raise ValueError("E needs 150 int16 inputs")
    if len(weight_row) < 150:
        raise ValueError("E weight row needs at least 150 int16 values")
    z = _dot_s32(weight_row, x150, 150)
    return clamp_s16(max(0, (z + 0x800) >> 12))


def e_layer(weight_rows, x150) -> list[int]:
    return [e_row(row, x150) for row in weight_rows]


def f_row(weight16, hidden15) -> int:
    """F 阶段一行：15 个有效列的无缩放 signed32 点积；col15 被跳过。"""
    if len(hidden15) != 15:
        raise ValueError("F needs 15 int16 hidden values")
    if len(weight16) < 15:
        raise ValueError("F weight row needs at least 15 values")
    return _dot_s32(weight16, hidden15, 15)


def f_layer(weight_rows, hidden15) -> list[int]:
    return [f_row(row, hidden15) for row in weight_rows]


def d_one(feature_s16: int, gate_u16: int) -> int:
    """D 的 1 个输出（公共 ZIMA 旧 t0 语义）。

    P = s32(feature * gate)
    off = +0x800 if P < 0 else -0x800
    out = clamp_s16((P + off) >> 12)

    注意：这是一个非对称、在零点不单调的量化映射（P=0 -> -1，P=-1 -> 0）。
    它来自实际 PE 比较/选择序列；若后续硅上证明 compare/select 极性不同，
    本函数需要整体切换，不能在单个 stage 内局部修正。
    """
    p = wrap32(s16(feature_s16) * (gate_u16 & 0xFFFF))
    off = 0x800 if p < 0 else -0x800
    return clamp_s16((wrap32(p + off)) >> 12)


def d_channel(feature12, gate_u16: int) -> list[int]:
    """D 的 1 个通道：12 个位置跳过 pos%4==3，得到 9 个 int16。"""
    if len(feature12) < 12:
        raise ValueError("D channel needs 12 input positions")
    return [d_one(feature12[pos], gate_u16)
            for pos in range(12) if pos % 4 != 3]


def d_layer(features300, gates25) -> list[int]:
    """D 的 25 通道（225 个输出），参数为原始 25×12 输入与 25 个 u16 gate。"""
    if len(features300) < 300 or len(gates25) < 25:
        raise ValueError("D needs 300 feature positions and 25 gates")
    out: list[int] = []
    for c in range(25):
        out.extend(d_channel(features300[12 * c:12 * c + 12], gates25[c]))
    return out


def g_row(features1350, weights1350, bias_u16: int) -> int:
    """G 的已验证单行公式（unit0 G0/G1，以及同构 PE 行）。

    S = s32(sum_{c=0..1349} s16(w[c]) * s16(feature[c]))
    T = s32(S + s16(bias) * 256)
    q = clamp_s16((T + 0x400) >> 11)
    out = q >= 0 ? q : (q * 0xA3D7 + 0x200000) >> 22

    两行同用 delta=+0x400。2026-12-27 旧版曾用 -0x400，依据是主机
    PE 仿真器快照的 C+ 对拍；它不是硅上实测。2026-12-28 的相机
    P0/P1/P2（record20=0，record21 斜坡/倒序斜坡）实测证明正 q 分支
    必须用 +0x400，且 FC29 输出按 Q16（1/65536）取整。P0/P1/P2 的
    三个分数在该模型下全部精确命中，旧 -0x400 在 P2 上差 1885 个
    Q16 档。负 q 分支的舍入仍未单独做过硅上探针，保持此式但标为 U。
    bias 按 signed16 解释，例如 0x8000 = -32768。
    """
    if len(features1350) < 1350 or len(weights1350) < 1350:
        raise ValueError("G row needs 1350 feature/weight values")
    s = _dot_s32(weights1350, features1350, 1350)
    t = wrap32(s + s16(bias_u16) * 256)
    q = clamp_s16((t + 0x400) >> 11)
    if q >= 0:
        return q
    return (q * 0xA3D7 + 0x200000) >> 22
