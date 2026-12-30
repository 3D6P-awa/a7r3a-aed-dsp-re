#!/usr/bin/env python3
import sys, struct, hashlib, collections
from pathlib import Path
sys.path[:0] = [
    r"E:\Agent\a7r3a-research\af-next\liveview-stage64\third_party\prism",
    r"E:\Agent\a7r3a-research\af-next\liveview-stage64",
    r"E:\Agent\a7r3a-research\af-next\native-aed-20261225",
]
import tools.research.zima_dsp_isa as z
from aed_native.layout import AedTemplate, DEFAULT_BINARY, DEFAULT_RECORDS

BIN = Path(r"E:\Agent\a7r3a-research\n15_extracted\sabin\sa_aed.bin")
OUT = Path(r"E:\Agent\A7R3A-sa_aed-all-overlays-static-audit-20261227.txt")
raw = BIN.read_bytes()
c = z.parse_sabin_container(raw, BIN.name)
nested = z.extract_nested_sub_images(raw, c.sub_images[0])[1]
T = AedTemplate(DEFAULT_BINARY, DEFAULT_RECORDS, require_original=True)

BOOT = {
    0: (0x50802638, 0x50800428, 0x5080265c, 0x5080037c),
    1: (0x51001b44, 0x510002e0, 0x51001b68, 0x51000234),
    2: (0x5180299c, 0x51800444, 0x518029c0, 0x51800398),
    3: (0x5200368c, 0x520006bc, 0x520036b0, 0x52000610),
    4: (0x52802f64, 0x528004f4, 0x52802f88, 0x52800448),
    5: (0x53004a0c, 0x53000e14, 0x53004a30, 0x53000d68),
    6: (0x53805684, 0x53800710, 0x538056a8, 0x53800664),
    7: (0x54005938, 0x540007c8, 0x5400595c, 0x54000684),
}
WINDOW_FILE = {
    0: (0x2900, 0x6a00), 1: (0xe800, 0x10f80), 2: (0x13980, 0x16d00),
    3: (0x21a00, 0x29a00), 4: (0x33100, 0x38c80), 5: (0x43080, 0x4cc00),
    6: (0x65400, 0xd6300), 7: (0xe6c00, 0xfa180),
}
FAMILIES = [
    ("B权重/偏置相关 record0–6,16,27,37", [(i, T.records[i]['data_offset'], T.records[i]['data_offset']+T.records[i]['span']) for i in [0,1,2,3,4,5,6,16,27,37]]),
    ("A conv5权重/偏置 record7–15,17", [(i, T.records[i]['data_offset'], T.records[i]['data_offset']+T.records[i]['span']) for i in [7,8,9,10,11,12,13,14,15,17]]),
    ("SE候选 record18–19", [(i, T.records[i]['data_offset'], T.records[i]['data_offset']+T.records[i]['span']) for i in [18,19]]),
    ("record20–21", [(i, T.records[i]['data_offset'], T.records[i]['data_offset']+T.records[i]['span']) for i in [20,21]]),
    ("FC头/bias record22–26,28–36（不含record27）", [(i, T.records[i]['data_offset'], T.records[i]['data_offset']+T.records[i]['span']) for i in list(range(22,27))+list(range(28,37))]),
]

RECORD_ROLE = {}
for _i in [0,1,3,5,27]:
    RECORD_ROLE[_i] = "B权重[12,64]候选"
for _i in [2,4,6,16,37]:
    RECORD_ROLE[_i] = "B bias[12]候选（配对U）"
for _i in [7,9,11,13,15]:
    RECORD_ROLE[_i] = "A conv5权重[30,12,5,5]候选"
for _i in [8,10,12,14,17]:
    RECORD_ROLE[_i] = "A conv5 bias[30]候选"
RECORD_ROLE[18] = "SE门控候选 150→15"
RECORD_ROLE[19] = "SE门控候选 15→150"
RECORD_ROLE[20] = "record20 1350→100权重/100行"
RECORD_ROLE[21] = "record20 bias[100]"
for _i in list(range(22,27)) + list(range(28,37)):
    RECORD_ROLE[_i] = "FC头权重/bias候选"

_family_ids = [i for _, rs in FAMILIES for i, _, _ in rs]
assert sorted(_family_ids) == sorted(T.records), "record family partition mismatch"
assert sum(b-a for _, rs in FAMILIES for _, a, b in rs) == sum(o['span'] for o in T.records.values())
FINE_GAPS_N6 = [
    (0x65400,0x69d30), (0x69d90,0x69dfc), (0x69e34,0x6ae90),
    (0x6bf30,0x6c158), (0xd62c0,0xd6300),
]

# 尾部 PE codebook 表：overlay -> (文件起, 文件止, 核数)
# 每个核 0x40B 目录 = 8*(u32 相对偏移,u32 count)；未用项=(0,0xffffffff)。
TAIL_TABLE = {
    0: (0xAA18,0xE4C0,4),
    2: (0x1C248,0x216C0,6),
    3: (0x2DBC8,0x32D10,4),
    4: (0x3CAD8,0x42C90,6),
    5: (0x54C78,0x65010,6),
    6: (0xDC248,0xE6810,6),
    7: (0x1003E0,0x107D00,6),
}

def union(ranges):
    ranges = sorted((a,b) for a,b in ranges if b>a)
    out = []
    for a,b in ranges:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a,b))
    return out

def gaps_in(lo,hi,cov):
    cov = [(max(a,lo),min(b,hi)) for a,b in cov if b>lo and a<hi]
    cov = union(cov)
    gs=[]; cur=lo
    for a,b in cov:
        if a>cur: gs.append((cur,a))
        cur=max(cur,b)
    if cur<hi: gs.append((cur,hi))
    return gs

def count_u(blob, size, width, val):
    return sum(1 for off in range(0,len(blob)-width+1,size) if int.from_bytes(blob[off:off+width],'little')==val)

def hexdump(abs_off, n=256, width=16):
    data = raw[abs_off:min(abs_off+n, len(raw))]
    lines=[]
    for i in range(0,len(data),width):
        chunk=data[i:i+width]
        lines.append(f"  {abs_off+i:08X}: " + " ".join(f"{b:02X}" for b in chunk))
    return lines

record_ranges = [(T.records[i]['data_offset'], T.records[i]['data_offset']+T.records[i]['span'], i) for i in sorted(T.records)]
ptrs = {r['ptr_word'] for r in T.records.values()}

tail_summary = {}
tail_arrays = []
for i,(ts,te,ncore) in TAIL_TABLE.items():
    o = nested[i]
    cur = ncore * 0x40
    per_core = []
    core_rows = []
    used_prefix = True
    all_valid = True
    for core in range(ncore):
        row = []
        core_items = []
        seen_empty = False
        for k in range(8):
            off,cnt = struct.unpack_from("<II", raw, ts + core*0x40 + k*8)
            if cnt == 0xFFFFFFFF:
                assert off == 0, (i,core,k,off)
                seen_empty = True
                continue
            if seen_empty:
                used_prefix = False
            assert off == cur, (i,core,k,off,cur)
            ab = ts + off
            blob = raw[ab:ab+cnt*24]
            nb,s0,s1 = z._check_pe_vliw_planes(blob)
            valid = (nb == cnt and s0 and s1)
            all_valid &= valid
            sha = hashlib.sha256(blob).hexdigest()
            tail_arrays.append((i,core,k,off,cnt,ab,sha,valid))
            row.append(cnt)
            core_items.append((k,off,cnt,ab,sha))
            cur = off + cnt*24
        per_core.append(row)
        core_rows.append(core_items)
    assert used_prefix, ("non-prefix directory", i)
    assert all_valid, ("invalid tail codebook", i)
    tail_align = te - ts - cur
    assert tail_align in (0,8), (i,tail_align)
    if tail_align:
        assert raw[te-tail_align:te] == b"\x00"*tail_align
    pa = o.file_offset + o.payload_offset
    pe_segs = [sg for sg in o.segments if sg.pe_bundle_count is not None]
    assert len(pe_segs) == ncore, (i,len(pe_segs),ncore)
    k0_eq_seg = []
    for core in range(ncore):
        k0 = core_rows[core][0]
        assert k0[0] == 0
        sg = pe_segs[core]
        sa = pa + sg.src_offset
        k0_eq_seg.append(raw[k0[3]:k0[3]+k0[2]*24] == raw[sa:sa+sg.size])
    assert all(k0_eq_seg), ("k0 != loaded PE segment", i, k0_eq_seg)
    tail_summary[i] = {
        "range":(ts,te), "ncore":ncore, "headers":ncore*0x40,
        "per_core":per_core, "arrays":sum(len(r) for r in core_rows),
        "bundles":sum(cnt for row in per_core for cnt in row),
        "data_bytes":sum(cnt*24 for row in per_core for cnt in row),
        "align":tail_align, "k0_eq_seg":k0_eq_seg,
    }

_tail_offset_set = {a[5] for a in tail_arrays}
_tail_shas = {a[6] for a in tail_arrays}
_found_codebooks = z.extract_embedded_pe_codebooks(raw)
_found_offsets = {off for off,_ in _found_codebooks}
assert _tail_offset_set <= _found_offsets
assert len(tail_arrays) == 136
assert sum(x["data_bytes"] for x in tail_summary.values()) == 219912
assert sum(x["bundles"] for x in tail_summary.values()) == 9163
assert len(_tail_shas) == 52

lines=[]
def w(s=''): lines.append(s)

w("A7R3A sa_aed.bin 全部 overlay 静态盘点")
w("日期：2026-12-27")
w("修订1：新增尾部PE codebook表识别(136数组全部有效)；尾部不再计入未归类；未归类大区间仅余N6两段。")
w("范围：只读原版二进制/既有静态解析；未连相机、未写Flash、未执行固件。")
w("证据等级：已确认D=原版字节/解析器/段表/字面量；推测/U=语义或调用者未闭合。")
w()

# primary
top = c.sub_images[0]
w("="*78)
w("0. 文件与 primary 子镜像")
w("="*78)
w(f"文件：{BIN.name}，{len(raw)} B (0x{len(raw):X})")
w(f"MD5：4c22de8c53b0a77f63e843bd7675f401")
w(f"SHA-256：a3e0d18dea450b1faf49ace7cba0ba1eb1cd3f118b88d21e076438b584a2e93d")
w(f"top primary：file_offset=0x{top.file_offset:X}，len=0x{top.byte_length:X} ({top.byte_length}B)，end=0x{top.file_offset+top.byte_length:X}")
w(f"  entry_va=0x{top.entry_va:X}，isa_class=0x{top.isa_class:X}，core_mask=0x{top.core_mask:X}，payload_offset=0x{top.payload_offset:X}")
w("  primary DmaSegment 源覆盖（绝对文件偏移）：")
for sg in top.segments:
    ab=top.file_offset+top.payload_offset+sg.src_offset
    w(f"    seg{sg.index:2d} {sg.form:9s} pe={str(sg.pe_bundle_count):4s} file=[0x{ab:X},0x{ab+sg.size:X}) size=0x{sg.size:X} dst=0x{sg.dst_addr:X}")
w("  primary已确认：6个scalar mem_flat段(0x800/0x4000/0x4800/0x5000/0x8000/0x8800) + 6份37-bundle PE codebook，")
w("  37-bundle主kernel=2D Q23 affine-warp/Q12 bilinear；只作primary kernel，不用于nested6 AED眼网络。")
w("  推测/U：primary的运行期外部调用者(sa manager/ODL)未在本次静态盘点中逐条闭合。")
w()

w("="*78)
w("1. 八个 nested overlay 总表")
w("="*78)
w("列说明：header文件偏移为nested子镜像起点；window base为加载SA窗口VA；window file为该窗口在文件中的范围。")
w("调用者1=窗口内boot stub调用关系(Stage58已确认)；外部加载器/选择器U。")
w()
header = "ov | hdr_file | len(B) | end | windowVA | window_file | win_len | core | scalar/PE | boot(init,main,cleanup,tail)"
w(header)
w("-"*len(header))
rows=[]
for i,o in enumerate(nested):
    hf=o.file_offset; end=hf+o.byte_length
    wb=0x50800000+i*0x800000
    wf=WINDOW_FILE[i]
    nscalar=sum(1 for s in o.segments if s.pe_bundle_count is None)
    npe=sum(1 for s in o.segments if s.pe_bundle_count is not None)
    cb0=next((s.pe_bundle_count for s in o.segments if s.pe_bundle_count is not None),None)
    cb1=next((s.pe_bundle_count for s in o.segments if s.pe_bundle_count is not None and s.index> (next(j for j,s2 in enumerate(o.segments) if s2.pe_bundle_count is not None))), cb0)
    w(f"N{i} | 0x{hf:X} | {o.byte_length} (0x{o.byte_length:X}) | 0x{end:X} | 0x{wb:08X} | 0x{wf[0]:X}..0x{wf[1]:X} | 0x{wf[1]-wf[0]:X} | 0x{o.core_mask:X} | {nscalar}/{npe} (cb0={cb0},cb1={cb1}) | " + ", ".join(hex(x) for x in BOOT[i]))
w()
w("窗口VA字面量交叉引用（u32对齐字节事实；只证明字面量出现，不证明分支/调用关系；关系U）：")
w("ov | windowVA | 本overlay次数 | 其他overlay次数 | 其他overlay分布")
for i,o in enumerate(nested):
    va=0x50800000+i*0x800000
    per=[]
    for j,q in enumerate(nested):
        b=raw[q.file_offset:q.file_offset+q.byte_length]
        per.append(count_u(b,4,4,va))
    other={f"N{j}":n for j,n in enumerate(per) if j!=i and n}
    w(f"N{i} | 0x{va:08X} | {per[i]} | {sum(per)-per[i]} | " + (", ".join(f"{k}:{v}" for k,v in other.items()) if other else "-"))
w("说明：本overlay内的出现含子镜像头部自引用；跨overlay引用是候选调用/分发表线索，需反汇编确认。")
w()
w("已确认(D)：")
w("  - 8个overlay均为isa_class=0x3442、entry_va=0x800字段、窗口基址=0x50800000+0x800000*i。")
w("  - 每个窗口起始有boot stub；上表boot四项是窗口内已确认调用/尾跳地址，不是外部调用者地址。")
w("  - N6窗口对应文件0x65400..0xD6300，F/前端/stage11/record表/record数据在此窗口或同overlay内。")
w("推测/U：")
w("  - 外部谁选择/加载N0..N7(ODL/SA manager/overlay dispatcher)未逐条确认；")
w("  - entry_va=0x800是字段/加载目的之一，不代表已执行入口；实际窗口入口是windowVA的boot stub。")
w()

w("="*78)
w("2. 每overlay段明细（绝对文件偏移/大小/加载目的）")
w("="*78)
for i,o in enumerate(nested):
    hf=o.file_offset; payload_abs=hf+o.payload_offset
    w(f"--- N{i} hdr=0x{hf:X} payload_abs=0x{payload_abs:X} window=0x{0x50800000+i*0x800000:08X} ---")
    for sg in o.segments:
        ab=payload_abs+sg.src_offset
        w(f"  seg{sg.index:2d} {sg.form:9s} src_file=[0x{ab:X},0x{ab+sg.size:X}) size=0x{sg.size:X} dst=0x{sg.dst_addr:X} pe_bundles={sg.pe_bundle_count}")
    w()

w("="*78)
w("3. 权重/记录引用区间（按overlay）")
w("="*78)
w("已确认(D)：N6窗口内包含record0–37共38条记录；其余N0–N5,N7未发现record数据区间/描述符指针word(ptr_word)或record数据VA引用。")
w("  - 所有38条record ptr_word在全文件唯一命中；N6内rec_ptr_hits=38，rec_data_inside=38；其余overlay均为0。")
w("  - 记录数据区[0x6C158,0xD62C0)包含38条数据span，总计434,536B（另 descriptor表0x6AE90..0x6BF30）。")
w("  - N6记录族区间：")
for name,rs in FAMILIES:
    tot=sum(b-a for _,a,b in rs)
    lo=min(a for _,a,b in rs); hi=max(b for _,a,b in rs)
    w(f"      {name}: {len(rs)}条, 区间并集跨度[0x{lo:X},0x{hi:X})，各条sum={tot}B（逐条区间见Stage69 records69.json）")
w(f"  分组核对：5族共{len(_family_ids)}条、各条span合计{sum(T.records[i]['span'] for i in _family_ids):,}B，与38条record合计一致。")
w("  注：以上B/A/SE/FC族名是既有形状与指针研究得到的‘候选角色’；偏移/span是已确认D。")
w()
w("全部38条record逐条区间（绝对文件偏移；D）：")
w("rec | file_range | span(B) | 候选角色")
w("---:|------------|--------:|---------")
for i in sorted(T.records):
    r=T.records[i]; a=r['data_offset']; b=a+r['span']
    w(f"{i:02d} | 0x{a:X}..0x{b:X} | {r['span']} | {RECORD_ROLE[i]}")
w("  - 其余overlay：没有对上述record0–37的直接权重引用；其未归类数据区间中的自有表/权重未映射(U)，不能断言没有自有数据。")
w("  - primary：没有record0–37引用；主kernel codebook37-bundle(6份)，无独立大权重表。")
w()

w("="*78)
w("4. DMA 源/目的/长度")
w("="*78)
w("N6已解析DMA(来自Stage69 69-A1及Stage60)：")
w("  helper 0x538015bc: desc[0]=r4&mask; desc[1]=0xc0000000|r5; desc[2]=desc[3]=(r6-1)<<16; desc[4]=1; desc[5]=0x40000000")
w("  序言5条(内联构造; H2候选方向 word1本地0x16000→word0副本):")
for idx,(src,dst) in enumerate([(0x5000,0x16000),(0xd000,0x16000),(0xf000,0x16000),(0x11000,0x16000),(0x13000,0x16000)],1):
    w(f"    P{idx}: word0=0x{src:X} word1/tag=0xc00{dst:05X} len=0x1A40 (6720B)  [H2 put:0x16000→0x{src:X}]")
w("  D1–D4(helper 0x538015bc; 调用点0x538028de/e6/ee/f6):")
for s,d in [("D1",(0x16030,0xb020)),("D2",(0x4000,0x16030)),("D3",(0x5000,0x16030)),("D4",(0x6000,0x16030))]:
    src,dst=d; w(f"    {s}: word0=0x{src:X} word1/tag=0xc00{dst:05X} len=0x0A8C (2700B)")
w("  record18/19权重装载(低页描述符; H0解释=word0为权重VA, word1为本地；H2 get方向=对端→本地):")
w("    E前: word0=0x5382B978(record18 data VA) → word1/local 0xB170, desc len字段0x11CF0000→4560B")
w("         main-trace step38828/38902(r5=0x11CF0000,r7=0x11D0)修正了Stage69对rec18误记的0x12BF0000/4800B。")
w("    F前: word0=0x5382CB48(record19 data VA) → word1/local 0xB298, desc len字段0x12BF0000→4800B（与record19 span一致）")
w("    上述4800B均为描述符编码长度(D)；连续拷贝行为/多读240B的目的与效果U。")
w("  Stage55/69补充6×0x800 loop(未列入11条)：[0x14000+u*0x800]↔0xC520, len0x540；H2 put方向=本地C520→peer14000+u*0x800(U待提交口确认)")
w("  方向结论：24B描述符无unit/page/step字段；H0(word0源,word1目标)与H1(word1源,word0目标)互相冲突；")
w("             H2(word1=本地侧; get/put由提交端口/命令决定)最能解释输入广播与权重装载；提交口MMIO序列待比较(U)。")
w()
w("其余overlay DMA：")
w("  - N0–N5,N7 未检出满足(word4=1,word5=0x40000000,word2==word3,tag)的24B静态descriptor模式；")
w("    未包含0x1A3F0000/0xC0016000常量；不能据此断言无DMA(代码可能动态构造或使用不同编码，U)。")
w("  - MMIO常量对齐u32出现次数(nonzero)：")
for i,o in enumerate(nested):
    b=raw[o.file_offset:o.file_offset+o.byte_length]
    vals={v:0 for v in [0x48230,0x48234,0x48208,0x48200,0x48030,0x48218]}
    for off in range(0,len(b)-3,4):
        x=struct.unpack_from('<I',b,off)[0]
        if x in vals: vals[x]+=1
    w("    N%d: "%i + ", ".join(f"0x{k:X}={v}" for k,v in vals.items() if v))
w("  这只能证明这些overlay含DMA/门铃MMIO常量，不能给出各自DMA源/目的/长度；非N6的DMA表未解(U)。")
w()

w("="*78)
w("5. 常量扫描（对齐字面量；仅为原始字节计数，不等于语义使用）")
w("="*78)
w("列：u32=0x3C(60), u16=0x003C(60), raw_u32=0x1A40, 编码len_u32=0x1A3F0000, u32=0x16000, u32=0x16030, u32=0xC0016000")
w("ov | u32_60 | u16_60 | raw_1a40 | enc_1a3f0000 | u32_16000 | u32_16030 | u32_c0016000")
for i,o in enumerate(nested):
    b=raw[o.file_offset:o.file_offset+o.byte_length]
    vals={
        'u32_60':count_u(b,4,4,0x3c), 'u16_60':count_u(b,2,2,0x3c),
        'raw_1a40':count_u(b,4,4,0x1a40), 'enc_1a3f0000':count_u(b,4,4,0x1a3f0000),
        'u32_16000':count_u(b,4,4,0x16000), 'u32_16030':count_u(b,4,4,0x16030),
        'u32_c0016000':count_u(b,4,4,0xc0016000),
    }
    w(f"N{i} | {vals['u32_60']} | {vals['u16_60']} | {vals['raw_1a40']} | {vals['enc_1a3f0000']} | {vals['u32_16000']} | {vals['u32_16030']} | {vals['u32_c0016000']}")
w("判读：")
w("  - 已确认语义：只有N6的0x16000是输入缓冲基址、0x1A3F0000/0xC0016000是序言DMA长度/目标tag常量、0x16000在N6的6次出现中至少参与输入/命令描述。")
w("  - raw u32=0x1A40在全部overlay均为0；0x1A40以编码长度0x1A3F0000出现，只在N6有1次(已确认)。")
w("  - N3/N5/N7出现0x16000字面量(N3:1,N5:7,N7:2)，但未发现对应0x1A3F0000/0xC0016000/DMA序列；不能认定为AED输入0x16000使用(U)。")
w("  - 0x16030字面量只在N6出现2次(已确认属D1–D4段源/目的参数域)；其他overlay为0。")
w("  - 60(u32=0x3C/u16=0x003C)在多个overlay出现；N6 u32=43/u16=303；这些可能是指令立即数/表值，未逐处证明是通道数60；仅记字节事实(U语义)。")
w()

w("="*78)
w("6. 尾部 PE codebook 表（修订1；D）")
w("="*78)
w("已确认(D)：7个尾部区间都是‘每核目录 + PE VLIW codebook数组’结构，而非普通24B记录或调试行号。")
w("  目录格式：每核0x40B = 8×(u32 相对偏移,u32 条数)；未用项=(0,0xFFFFFFFF)，已用项是0..K-1前缀。")
w("  数据布局：每条目占24B但为SoA三平面：p0[n] qword，接p1[n] qword，再接p2[n] qword。")
w("  解码：n=cnt；p0/p1/p2各取n个u64后 decode_pe_vliw_bundle(p0[i],p1[i],p2[i])。")
w("  因此不能把物理上的24B块当作一条AoS记录来解字段。")
for i in sorted(tail_summary):
    x=tail_summary[i]; ts,te=x["range"]
    w(f"  N{i}: file=[0x{ts:X},0x{te:X}) total={te-ts}B; header={x['headers']}B; arrays={x['arrays']}; "
      f"bundles={x['bundles']}; data={x['data_bytes']}B; align={x['align']}B; k0==loaded_segment={all(x['k0_eq_seg'])}")
    w(f"       每核目录count(按k顺序): {x['per_core']}")
w(f"  合计：{len(tail_arrays)}个数组；{sum(x['bundles'] for x in tail_summary.values())}个bundle；"
  f"数组数据{sum(x['data_bytes'] for x in tail_summary.values())}B；目录{sum(x['headers'] for x in tail_summary.values())}B；"
  f"对齐{sum(x['align'] for x in tail_summary.values())}B；尾部总计{sum(te-ts for ts,te in (v['range'] for v in tail_summary.values()))}B。")
w(f"  全部{len(tail_arrays)}个数组通过PE VLIW校验：bundles匹配、slot0签名=True、slot1 NOP=True；可逐bundle解码。")
w(f"  其中每核第0数组共{sum(x['ncore'] for x in tail_summary.values())}个，与对应DmaSegment PE codebook逐字节相等；其余数组也是有效codebook。")
w(f"  尾部数组唯一SHA-256数={len(_tail_shas)}。")
_found_unique={hashlib.sha256(raw[off:off+len(b)*24]).hexdigest() for off,b in _found_codebooks}
w(f"  全文件嵌入codebook扫描：{len(_found_codebooks)}个实例、{sum(len(b) for _,b in _found_codebooks)}个bundle、"
  f"{sum(len(b)*24 for _,b in _found_codebooks)}B；唯一{len(_found_unique)}个。其中{len(tail_arrays)}个实例在尾部，"
  f"{len(_found_codebooks)-len(tail_arrays)}个是primary/DmaSegment中的codebook。无尾部数组漏检。")
w("  判读：这是每核的codebook目录/代码库（第0项是已加载主codebook的副本；其余为额外有效codebook）。")
w("  它不属于网络权重，也不是已确认的调试/行号信息。尾部未列入DmaSegment，运行期是否/如何加载以及额外项用途U。")
w()

w("="*78)
w("7. 未被record或已知代码/DMA段覆盖的区间（未归类）")
w("="*78)
w("覆盖定义：")
w("  N0–N5,N7代码覆盖 = 各自window区间(上表window_file) + 全部DmaSegment源区间 + 尾部PE codebook表；window区间整体按已知代码区计入(保守取向)。")
w("  record覆盖 = N6的38条record数据span；")
w("  N6代码/record覆盖采用Stage69细粒度结果：window内已知代码/引用表/描述符 + 5个scalar段 + 6份PE codebook + 38条record + 尾部codebook表；window内未解释细分另列。")
w("  未归类 = overlay文件范围内扣除上述覆盖后的字节；>=4096B单列，小间隙另列。")
w("重要：N0–N5,N7的window区整体算代码，不代表每字节都是指令；未归类也不等于空白/未被引用，可能是表/内联数据/别名引用，语义U。")
w()
w("大区间(>=4096B)：")
w("ov | 区间 | 大小(B) | 备注")
w("---|------|--------:|-----")
large_gaps=[]
small_gaps=[]
for i,o in enumerate(nested):
    hf=o.file_offset; end=hf+o.byte_length; payload_abs=hf+o.payload_offset
    if i==6:
        gs=list(FINE_GAPS_N6)
        if WINDOW_FILE[i][0] > hf:
            gs.insert(0,(hf,WINDOW_FILE[i][0]))
    else:
        seg_ranges=[]
        for sg in o.segments:
            ab=payload_abs+sg.src_offset; seg_ranges.append((ab,ab+sg.size))
        rec=[(a,b) for a,b,j in record_ranges if a>=hf and b<=end]
        extra=[]
        if i in TAIL_TABLE:
            extra=[TAIL_TABLE[i][:2]]
        gs=gaps_in(hf,end,seg_ranges+[WINDOW_FILE[i]]+rec+extra)
    for a,b in gs:
        if b-a>=4096:
            note="Stage69 window未解释；非空白" if i==6 and a>=WINDOW_FILE[i][0] else "overlay头/尾等未归类段；非空白"
            w(f"N{i} | 0x{a:X}..0x{b:X} | {b-a} | {note}")
            large_gaps.append((i,a,b))
        else:
            small_gaps.append((i,a,b))
w()
w("小于4096B的未归类间隙（不附hex；多为overlay头部/对齐间隙）：")
for i,a,b in small_gaps:
    w(f"  N{i}: 0x{a:X}..0x{b:X} ({b-a}B)")
w()
w("大区间(>=4096B)前256字节十六进制：")
w()
# hex blocks for big gaps
for i,a,b in large_gaps:
    label=f"N{i} 0x{a:X}..0x{b:X} ({b-a}B)"
    w(f"[{label}] first256 bytes:")
    for hxline in hexdump(a,256):
        w(hxline)
    w()

w("="*78)
w("8. 已确认 vs 推测/U 汇总")
w("="*78)
w("已确认(D)：")
w("  - primary+8 nested结构；窗口基址序列；8个窗口boot stub内部调用/尾跳表。")
w("  - 各overlay段表/大小/加载目的/PE codebook份数；N6 record0–37数据区间与引用；其余overlay无record引用。")
w("  - N6已解析DMA：5序言+4 D+record18/19权重装载；MMIO常量计数；所有overlay的60/0x1a40编码/0x16000字面量计数。")
w("  - 主6×37 affine warp属于primary；nested6眼网络codebook113/110独立。")
w("  - 7个尾部是每核PE codebook目录：136数组/9163 bundle/219,912B数据；全部通过SoA三平面codebook校验。")
w("  - 全文件嵌入codebook扫描152实例/10,859 bundle/260,616B；尾部136全部被扫描命中，无漏项。")
w("推测/U：")
w("  - N0–N5,N7各自外部加载者/选择器；其DMA源/目的/长度/运行期port。")
w("  - N0–N5,N7未归类区间的语义（含自有权重/表/内联数据等；非空白）；是否有自有60通道层/前层。")
w("  - N6 DMA H0/H1/H2方向（H2为当前最自洽候选，需提交MMIO端口序列确认）。")
w("  - N6 0x16000的60×7×7输入数据由谁/哪层产生。")
w("  - 尾部额外codebook的运行期加载/选择用途；尾部未列入DmaSegment，是否被运行期使用U。")
w("  - N6 window未解释段的完整语义。")
w("  - 0x16000在N3/N5/N7字面量是否语义输入缓冲；60字面量是否通道数。")
w()

OUT.write_text("\n".join(lines)+"\n", encoding="utf-8")
print("wrote", OUT, "lines", len(lines), "bytes", OUT.stat().st_size)
