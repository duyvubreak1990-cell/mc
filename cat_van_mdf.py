#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Phan mem Toi uu hoa Cat Van MDF
Cutting Optimization Pro 2.0
Thuat toan: MaxRects (Best Short Side Fit) + Multi-Strategy
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import json
import copy
import math
import os
from typing import List, Optional

# ─────────────────────────────────────────────────────────────────────────────
# DATA MODELS
# ─────────────────────────────────────────────────────────────────────────────

class CutPiece:
    """Manh can cat"""
    def __init__(self, length=0.0, width=0.0, quantity=1, material="",
                 rotatable=True, label="", customer=""):
        self.length   = float(length)
        self.width    = float(width)
        self.quantity = int(quantity)
        self.material = str(material)
        self.rotatable = bool(rotatable)
        self.label    = str(label)
        self.customer = str(customer)


class StockBoard:
    """Tam nguyen lieu trong kho"""
    def __init__(self, length=2440.0, width=1830.0, quantity=100,
                 material="Compact 1400", label="", price=0.0,
                 cut_away=False, priority=0):
        self.length   = float(length)
        self.width    = float(width)
        self.quantity = int(quantity)
        self.material = str(material)
        self.label    = str(label)
        self.price    = float(price)
        self.cut_away = bool(cut_away)
        self.priority = int(priority)


class PlacedPiece:
    def __init__(self, piece: CutPiece, x, y, w, h, rotated=False, piece_index=0):
        self.piece       = piece
        self.x           = x
        self.y           = y
        self.w           = w
        self.h           = h
        self.rotated     = rotated
        self.piece_index = piece_index


class CuttingResult:
    def __init__(self, board: StockBoard, board_num: int):
        self.board   = board
        self.board_num = board_num
        self.placed_pieces: List[PlacedPiece] = []

    @property
    def area_used(self):
        return sum(p.w * p.h for p in self.placed_pieces)

    @property
    def area_total(self):
        return self.board.length * self.board.width

    @property
    def utilization(self):
        return self.area_used / self.area_total if self.area_total > 0 else 0.0


# ─────────────────────────────────────────────────────────────────────────────
# MAXRECTS ALGORITHM  (tốt hơn nhiều so với Guillotine)
# ─────────────────────────────────────────────────────────────────────────────
#
# Thuật toán MaxRects theo dõi TẤT CẢ vùng trống tối đa (maximal free rects)
# thay vì chỉ chia guillotine → lấp đầy khoảng trống hiệu quả hơn.
# Kết hợp với thử 6 chiến lược sắp xếp + chọn kết quả tốt nhất.
#

class FreeRect:
    __slots__ = ('x', 'y', 'w', 'h')
    def __init__(self, x, y, w, h):
        self.x = x; self.y = y; self.w = w; self.h = h


class MaxRectsPacker:
    """
    MaxRects – Best Short Side Fit (BSSF).
    Sau mỗi lần đặt mảnh, TẤT CẢ vùng trống bị ảnh hưởng đều được
    chia lại thành tối đa 4 vùng con, sau đó loại bỏ vùng bị chứa.
    Kết quả tốt hơn Guillotine từ 5–25%.
    """

    def __init__(self, board_w: float, board_h: float, blade: float = 3.0):
        self.W      = board_w
        self.H      = board_h
        self.blade  = blade
        self.free_rects: List[FreeRect] = [FreeRect(0, 0, board_w, board_h)]

    # ── public ────────────────────────────────────────────────────────────────

    def place(self, pw: float, ph: float, rotatable: bool = True) -> Optional[dict]:
        best_score   = float('inf')
        best_pos     = None
        best_rotated = False
        placed_w = placed_h = 0.0

        orientations = [(pw, ph, False)]
        if rotatable and abs(pw - ph) > 0.5:
            orientations.append((ph, pw, True))

        for w, h, rot in orientations:
            for r in self.free_rects:
                if w <= r.w + 0.01 and h <= r.h + 0.01:
                    # BSSF: tối thiểu hoá phần dư cạnh ngắn hơn
                    short = min(r.w - w, r.h - h)
                    long_ = max(r.w - w, r.h - h)
                    score = short * 100000 + long_
                    if score < best_score:
                        best_score   = score
                        best_pos     = (r.x, r.y)
                        best_rotated = rot
                        placed_w, placed_h = w, h

        if best_pos is None:
            return None

        x, y = best_pos
        self._update_free_rects(x, y, placed_w, placed_h)
        return {'x': x, 'y': y, 'w': placed_w, 'h': placed_h, 'rotated': best_rotated}

    # ── private ───────────────────────────────────────────────────────────────

    def _update_free_rects(self, px: float, py: float, pw: float, ph: float):
        b  = self.blade
        # Vùng bị chiếm (kể cả đường cắt)
        ox1, oy1 = px,        py
        ox2, oy2 = px + pw + b, py + ph + b   # mép phải/dưới bao gồm lưỡi cưa

        new_rects: List[FreeRect] = []
        surviving: List[FreeRect] = []

        for r in self.free_rects:
            rx2, ry2 = r.x + r.w, r.y + r.h
            # Không giao nhau → giữ nguyên
            if ox2 <= r.x or ox1 >= rx2 or oy2 <= r.y or oy1 >= ry2:
                surviving.append(r)
                continue
            # Giao nhau → chia thành tối đa 4 phần
            # Phần bên trái
            if r.x < ox1:
                new_rects.append(FreeRect(r.x, r.y, ox1 - r.x, r.h))
            # Phần bên phải
            if rx2 > ox2:
                new_rects.append(FreeRect(ox2, r.y, rx2 - ox2, r.h))
            # Phần phía trên (dùng toàn chiều rộng gốc)
            if r.y < oy1:
                new_rects.append(FreeRect(r.x, r.y, r.w, oy1 - r.y))
            # Phần phía dưới
            if ry2 > oy2:
                new_rects.append(FreeRect(r.x, oy2, r.w, ry2 - oy2))

        all_r = surviving + new_rects
        # Lọc vùng quá nhỏ
        min_s = max(2.0, b)
        valid = [r for r in all_r if r.w >= min_s and r.h >= min_s]
        # Loại bỏ vùng bị chứa hoàn toàn bởi vùng khác
        self.free_rects = self._remove_dominated(valid)

    @staticmethod
    def _remove_dominated(rects: List[FreeRect]) -> List[FreeRect]:
        n = len(rects)
        dominated = bytearray(n)   # nhanh hơn list[bool]
        for i in range(n):
            if dominated[i]: continue
            ri = rects[i]
            for j in range(n):
                if i == j or dominated[j]: continue
                rj = rects[j]
                # ri bị chứa bởi rj?
                if rj.x <= ri.x and rj.y <= ri.y \
                        and rj.x + rj.w >= ri.x + ri.w \
                        and rj.y + rj.h >= ri.y + ri.h:
                    dominated[i] = 1
                    break
        return [r for i, r in enumerate(rects) if not dominated[i]]


# ─────────────────────────────────────────────────────────────────────────────
# MULTI-STRATEGY OPTIMIZATION DRIVER
# ─────────────────────────────────────────────────────────────────────────────

def _run_single_pass(all_items: list,
                     available: list,
                     blade: float) -> List[CuttingResult]:
    """Chạy một lượt xếp với danh sách mảnh đã được sắp xếp sẵn."""
    board_used = {id(b): 0 for b in available}
    results: List[CuttingResult] = []
    remaining = list(all_items)

    while remaining:
        board = next((b for b in available
                      if board_used[id(b)] < b.quantity), None)
        if board is None:
            break

        board_used[id(board)] += 1
        packer  = MaxRectsPacker(board.length, board.width, blade)
        result  = CuttingResult(board, board_used[id(board)])
        leftover: list = []

        for pidx, piece in remaining:
            placed = packer.place(piece.length, piece.width, piece.rotatable)
            if placed:
                result.placed_pieces.append(PlacedPiece(
                    piece=piece,
                    x=placed['x'], y=placed['y'],
                    w=placed['w'], h=placed['h'],
                    rotated=placed['rotated'],
                    piece_index=pidx
                ))
            else:
                leftover.append((pidx, piece))

        results.append(result)
        remaining = leftover
        if not leftover:
            break

    return results


def _score(results: List[CuttingResult]) -> float:
    """Điểm thấp hơn = tốt hơn.
    Ưu tiên: ít tấm → lãng phí ít."""
    if not results:
        return float('inf')
    n      = len(results)
    t_area = sum(r.area_total for r in results)
    u_area = sum(r.area_used  for r in results)
    waste  = 1.0 - u_area / t_area if t_area else 1.0
    return n * 10000 + waste * 100


# 6 chiến lược sắp xếp — thử hết, lấy kết quả tốt nhất
_STRATEGIES = [
    ("Diện tích giảm dần",   lambda t: -(t[1].length * t[1].width)),
    ("Chu vi giảm dần",      lambda t: -(t[1].length + t[1].width)),
    ("Cạnh dài giảm dần",    lambda t: -max(t[1].length, t[1].width)),
    ("Cạnh ngắn giảm dần",   lambda t: -min(t[1].length, t[1].width)),
    ("Dài rồi rộng",         lambda t: (-t[1].length, -t[1].width)),
    ("Rộng rồi dài",         lambda t: (-t[1].width,  -t[1].length)),
]


def optimize_cutting(cut_pieces: List[CutPiece],
                     stock_boards: List[StockBoard],
                     blade: float = 3.0,
                     progress_cb=None) -> List[CuttingResult]:
    """
    Thử 6 chiến lược sắp xếp với thuật toán MaxRects,
    trả về kết quả ít lãng phí nhất.
    progress_cb(i, total, strategy_name) — callback tiến độ (tuỳ chọn).
    """
    if not cut_pieces or not stock_boards:
        return []

    # Làm phẳng danh sách (nhân với số lượng)
    all_items: list = []
    for idx, piece in enumerate(cut_pieces):
        for _ in range(piece.quantity):
            all_items.append((idx, piece))

    available = sorted(
        [b for b in stock_boards if b.quantity > 0],
        key=lambda b: b.priority, reverse=True
    )
    if not available:
        return []

    best_results: Optional[List[CuttingResult]] = None
    best_score = float('inf')

    for i, (name, key_fn) in enumerate(_STRATEGIES):
        if progress_cb:
            progress_cb(i, len(_STRATEGIES), name)

        sorted_items = sorted(all_items, key=key_fn)
        try:
            results = _run_single_pass(sorted_items, available, blade)
            sc      = _score(results)
            if sc < best_score:
                best_score   = sc
                best_results = results
        except Exception:
            pass

    return best_results or []


# ─────────────────────────────────────────────────────────────────────────────
# COLOR PALETTE
# ─────────────────────────────────────────────────────────────────────────────

PIECE_COLORS = [
    '#90CAF9','#A5D6A7','#FFCC80','#CE93D8','#F48FB1',
    '#80DEEA','#FFEB3B','#BCAAA4','#B0BEC5','#EF9A9A',
    '#80CBC4','#C5E1A5','#FFE082','#B39DDB','#81D4FA',
    '#DCEDC8','#FFF9C4','#F8BBD9','#B2EBF2','#D7CCC8',
]


# ─────────────────────────────────────────────────────────────────────────────
# MINIMAL PDF WRITER  (không cần thư viện ngoài)
# ─────────────────────────────────────────────────────────────────────────────

class PDFWriter:
    """
    Tạo file PDF đa trang chứa sơ đồ cắt.
    Chỉ dùng built-in Python — không cần reportlab / fpdf2.
    Sử dụng font Helvetica (Type1, built-in trong mọi PDF viewer).
    Tọa độ PDF: góc dưới-trái = (0,0), y tăng lên trên.
    """
    PPM = 72.0 / 25.4          # points per mm
    PW  = 297.0 * (72.0/25.4)  # A4 landscape width  (pts)
    PH  = 210.0 * (72.0/25.4)  # A4 landscape height (pts)

    def __init__(self):
        self._pages: list = []   # list of content-stream strings

    # ── public ────────────────────────────────────────────────────────────────

    def add_board_page(self, result: 'CuttingResult', view_num: int, total: int,
                       cut_pieces: list):
        """Tạo một trang PDF cho một tấm ván."""
        lines: list = []
        W, H = self.PW, self.PH
        b     = result.board
        bw, bh = b.length, b.width
        margin  = self.PPM * 14        # 14 mm margin
        top_res = self.PPM * 14        # reserved for title
        bot_res = self.PPM * 10        # reserved for stats bar

        avail_w = W - 2 * margin
        avail_h = H - margin - top_res - bot_res
        scale   = min(avail_w / bw, avail_h / bh)

        # board origin (bottom-left in PDF)
        ox = margin + (avail_w - bw * scale) / 2
        oy = bot_res + (avail_h - bh * scale) / 2

        # ── title ────────────────────────────────────────────────────────────
        title = (f"Tam {view_num}/{total}  |  "
                 f"{int(bw)} x {int(bh)} mm  |  {b.material}  |  "
                 f"Su dung: {result.utilization*100:.1f}%  |  "
                 f"{len(result.placed_pieces)} manh cat")
        lines += [
            "BT", f"/F1 8 Tf",
            f"{margin:.1f} {H - self.PPM*9:.1f} Td",
            f"({self._esc(title)}) Tj", "ET"
        ]

        # ── board background (cream / wood tone) ─────────────────────────────
        lines += ["q", "1.00 0.97 0.88 rg", "0.20 0.20 0.20 RG", "1.5 w",
                  f"{ox:.2f} {oy:.2f} {bw*scale:.2f} {bh*scale:.2f} re B", "Q"]

        # ── pieces ────────────────────────────────────────────────────────────
        for placed in result.placed_pieces:
            cidx = placed.piece_index % len(PIECE_COLORS)
            r, g, b_c = self._hex2rgb(PIECE_COLORS[cidx])

            px = ox + placed.x  * scale
            # PDF y: flip (data y=0 is top, PDF y=0 is bottom)
            py = oy + (bh - placed.y - placed.h) * scale
            pw = placed.w * scale
            ph = placed.h * scale

            # fill + border
            lines += ["q",
                      f"{r:.3f} {g:.3f} {b_c:.3f} rg",
                      "0.35 0.35 0.35 RG", "0.4 w",
                      f"{px:.2f} {py:.2f} {pw:.2f} {ph:.2f} re B", "Q"]

            # dimension label
            if pw > 18 and ph > 10:
                fsize = max(5, min(8, int(min(pw, ph) / 5.5)))
                lbl   = f"{int(placed.w)}x{int(placed.h)}"
                if placed.rotated: lbl += "r"
                tw = len(lbl) * fsize * 0.52
                tx = px + pw / 2 - tw / 2
                ty = py + ph / 2 - fsize * 0.36
                lines += ["q", "0 0 0 rg",
                          "BT", f"/F1 {fsize} Tf",
                          f"{tx:.1f} {ty:.1f} Td",
                          f"({self._esc(lbl)}) Tj", "ET", "Q"]

        # ── cut lines (vertical + horizontal) ────────────────────────────────
        # Collect unique X and Y cut positions
        xs = sorted({placed.x + placed.w for placed in result.placed_pieces}
                    | {placed.x for placed in result.placed_pieces})
        ys = sorted({placed.y + placed.h for placed in result.placed_pieces}
                    | {placed.y for placed in result.placed_pieces})

        lines.append("q")
        lines.append("0.55 0.55 0.55 RG")
        lines.append("[3 2] 0 d")   # dashed
        lines.append("0.5 w")
        for x in xs:
            if 0 < x < bw:
                lx = ox + x * scale
                lines.append(f"{lx:.1f} {oy:.1f} m {lx:.1f} {oy + bh*scale:.1f} l S")
        for y in ys:
            if 0 < y < bh:
                ly = oy + (bh - y) * scale
                lines.append(f"{ox:.1f} {ly:.1f} m {ox + bw*scale:.1f} {ly:.1f} l S")
        lines.append("[] 0 d")  # reset dash
        lines.append("Q")

        # ── board border (solid, on top) ──────────────────────────────────────
        lines += ["q", "0 0 0 RG", "1.8 w",
                  f"{ox:.2f} {oy:.2f} {bw*scale:.2f} {bh*scale:.2f} re S", "Q"]

        # ── dimension annotations ─────────────────────────────────────────────
        # Width arrow (top of board)
        ay = oy + bh * scale + self.PPM * 5
        lines += ["q", "0 0 0 RG", "0.8 w",
                  f"{ox:.1f} {ay:.1f} m {ox + bw*scale:.1f} {ay:.1f} l S", "Q"]
        lines += ["BT", "/F1 7 Tf",
                  f"{ox + bw*scale/2 - 15:.1f} {ay + 3:.1f} Td",
                  f"({int(bw)} mm) Tj", "ET"]
        # Height arrow (left of board)
        ax = ox - self.PPM * 7
        lines += ["q", "0 0 0 RG", "0.8 w",
                  f"{ax:.1f} {oy:.1f} m {ax:.1f} {oy + bh*scale:.1f} l S", "Q"]
        lines += ["BT", "/F1 7 Tf",
                  f"{ax - 12:.1f} {oy + bh*scale/2 - 5:.1f} Td",
                  f"({int(bh)}) Tj", "ET"]

        # ── utilization bar (bottom) ──────────────────────────────────────────
        util  = result.utilization
        bar_x = margin; bar_y = self.PPM * 3
        bar_w = W - 2 * margin; bar_h = self.PPM * 4

        lines += ["q", "0.88 0.88 0.88 rg",
                  f"{bar_x:.1f} {bar_y:.1f} {bar_w:.1f} {bar_h:.1f} re f", "Q"]

        gc = (0.26, 0.63, 0.28) if util >= 0.70 else \
             (0.98, 0.55, 0.00) if util >= 0.50 else (0.90, 0.23, 0.21)
        lines += ["q", f"{gc[0]:.2f} {gc[1]:.2f} {gc[2]:.2f} rg",
                  f"{bar_x:.1f} {bar_y:.1f} {bar_w*util:.1f} {bar_h:.1f} re f", "Q"]

        stat = (f"{util*100:.1f}% su dung  |  "
                f"{(1-util)*100:.1f}% lang phi  |  "
                f"Luoi cat: blade  |  Manh: {len(result.placed_pieces)}")
        lines += ["q", "0 0 0 rg",
                  "BT", "/F1 6 Tf",
                  f"{bar_x + 4:.1f} {bar_y + self.PPM*1.2:.1f} Td",
                  f"({self._esc(stat)}) Tj", "ET", "Q"]

        self._pages.append("\n".join(lines))

    def add_summary_page(self, results: list, cut_pieces: list):
        """Trang tổng kết cuối PDF."""
        W, H = self.PW, self.PH
        margin = self.PPM * 15
        lines  = []

        # title
        lines += ["BT", "/F1 14 Tf",
                  f"{margin:.1f} {H - self.PPM*18:.1f} Td",
                  "(TONG KET TOI UU HOA CAT VAN MDF) Tj", "ET"]

        n_boards = len(results)
        n_placed = sum(len(r.placed_pieces) for r in results)
        n_total  = sum(p.quantity for p in cut_pieces)
        t_area   = sum(r.area_total for r in results)
        u_area   = sum(r.area_used  for r in results)
        util_avg = u_area / t_area * 100 if t_area else 0
        waste_m2 = (t_area - u_area) / 1_000_000

        summary_lines = [
            f"Tong tam van da dung : {n_boards}",
            f"Tong manh da cat     : {n_placed} / {n_total}",
            f"Su dung trung binh   : {util_avg:.1f}%",
            f"Lang phi trung binh  : {100-util_avg:.1f}%",
            f"Tong lang phi        : {waste_m2:.4f} m2",
            "",
            "CHI TIET TUNG TAM:",
        ]
        for r in results:
            summary_lines.append(
                f"  Tam #{r.board_num}:  {int(r.board.length)}x{int(r.board.width)} mm  "
                f"|  {len(r.placed_pieces)} manh  |  {r.utilization*100:.1f}% su dung"
            )

        y = H - self.PPM * 30
        for ln in summary_lines:
            lines += ["BT", "/F1 9 Tf",
                      f"{margin:.1f} {y:.1f} Td",
                      f"({self._esc(ln)}) Tj", "ET"]
            y -= self.PPM * 6
            if y < self.PPM * 15:
                break

        self._pages.append("\n".join(lines))

    def write(self, filepath: str):
        """Ghi file PDF."""
        # Object layout:
        #  1 = Catalog,  2 = Pages dict,  3 = Font
        #  4,5 = page1 (content + page obj),  6,7 = page2, ...
        obj: dict = {}

        # Font (Helvetica, no embedding needed)
        obj[3] = (b"<< /Type /Font /Subtype /Type1 "
                  b"/BaseFont /Helvetica "
                  b"/Encoding /WinAnsiEncoding >>")

        page_nums = []
        next_n = 4

        for content_str in self._pages:
            enc   = content_str.encode('latin-1', errors='replace')
            # content stream
            obj[next_n] = (
                f"<< /Length {len(enc)} >>\nstream\n".encode() +
                enc + b"\nendstream"
            )
            cn = next_n; next_n += 1
            # page dict
            obj[next_n] = (
                f"<< /Type /Page /Parent 2 0 R "
                f"/MediaBox [0 0 {self.PW:.2f} {self.PH:.2f}] "
                f"/Resources << /Font << /F1 3 0 R >> >> "
                f"/Contents {cn} 0 R >>"
            ).encode()
            page_nums.append(next_n); next_n += 1

        kids = " ".join(f"{n} 0 R" for n in page_nums)
        obj[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_nums)} >>".encode()
        obj[1] = b"<< /Type /Catalog /Pages 2 0 R >>"

        # Serialise
        body = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
        offsets: dict = {}
        for n in sorted(obj.keys()):
            offsets[n] = len(body)
            chunk = obj[n]
            if isinstance(chunk, str):
                chunk = chunk.encode('latin-1', errors='replace')
            body += f"{n} 0 obj\n".encode() + chunk + b"\nendobj\n\n"

        xref_off = len(body)
        max_n    = max(obj.keys())
        body    += f"xref\n0 {max_n+1}\n0000000000 65535 f \n".encode()
        for n in range(1, max_n + 1):
            body += f"{offsets[n]:010d} 00000 n \n".encode()
        body += (f"trailer\n<< /Size {max_n+1} /Root 1 0 R >>\n"
                 f"startxref\n{xref_off}\n%%EOF\n").encode()

        with open(filepath, 'wb') as f:
            f.write(body)

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _hex2rgb(h: str):
        h = h.lstrip('#')
        return (int(h[0:2],16)/255, int(h[2:4],16)/255, int(h[4:6],16)/255)

    @staticmethod
    def _esc(s: str) -> str:
        return (s.replace('\\','\\\\')
                 .replace('(','\\(')
                 .replace(')','\\)')
                 .encode('latin-1', errors='replace')
                 .decode('latin-1'))


# ─────────────────────────────────────────────────────────────────────────────
# MAIN APPLICATION
# ─────────────────────────────────────────────────────────────────────────────

class MDFCuttingApp:
    APP_TITLE = "Cutting Optimization Pro 2.0"

    def __init__(self):
        self.root = tk.Tk()
        self.root.title(self.APP_TITLE + " [Chua dang ky]")
        self.root.geometry("1380x780")
        self.root.minsize(1000, 600)

        # ---------- state ----------
        self.cut_pieces:      List[CutPiece]      = []
        self.stock_boards:    List[StockBoard]     = [
            StockBoard(2440, 1830, 100, "Compact 1400")
        ]
        self.cutting_results: List[CuttingResult] = []
        self.current_board_view = 0
        self.blade_thickness    = tk.DoubleVar(value=3.0)
        self.project_file       = None
        self.zoom_value         = 1.0

        self._setup_styles()
        self._build_menu()
        self._build_ui()

        self._refresh_stock_table()
        self._update_canvas_placeholder()

    # ══════════════════════════════════════════════════════════════════════════
    # STYLES
    # ══════════════════════════════════════════════════════════════════════════

    def _setup_styles(self):
        s = ttk.Style()
        s.theme_use('clam')
        s.configure('Treeview',           rowheight=22, font=('Segoe UI', 9))
        s.configure('Treeview.Heading',   font=('Segoe UI', 9, 'bold'),
                    background='#c8e6c9', foreground='#1b5e20')
        s.map('Treeview', background=[('selected', '#bbdefb')])
        s.configure('Green.TButton',  font=('Segoe UI', 9, 'bold'),
                    foreground='white', background='#43a047')
        s.configure('Blue.TButton',   font=('Segoe UI', 9),
                    foreground='white', background='#1976D2')

    # ══════════════════════════════════════════════════════════════════════════
    # MENU BAR
    # ══════════════════════════════════════════════════════════════════════════

    def _build_menu(self):
        mb = tk.Menu(self.root)
        self.root.config(menu=mb)

        # Tap tin
        fm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Tập tin", menu=fm)
        fm.add_command(label="Mới",            accelerator="Ctrl+N", command=self._new_project)
        fm.add_command(label="Mở...",           accelerator="Ctrl+O", command=self._open_project)
        fm.add_command(label="Lưu",             accelerator="Ctrl+S", command=self._save_project)
        fm.add_command(label="Lưu thành...",    command=self._save_project_as)
        fm.add_separator()
        fm.add_command(label="Xuất báo cáo...", command=self._export_report)
        fm.add_separator()
        fm.add_command(label="Thoát",           command=self.root.quit)

        # Cai dat
        cm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Cài đặt", menu=cm)
        cm.add_command(label="Cài đặt cắt...", command=self._show_settings)
        cm.add_command(label="Chiều dày lưỡi cắt...", command=self._show_settings)

        # Nguyen vat lieu
        mm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Nguyên vật liệu", menu=mm)
        mm.add_command(label="Thêm vật liệu mẫu", command=self._add_sample_materials)

        # Du an
        pm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Dự án", menu=pm)
        pm.add_command(label="Thông tin dự án", command=self._project_info)

        # San pham
        sm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Sản phẩm", menu=sm)
        sm.add_command(label="Nhập từ CSV...", command=self._import_pieces_csv)
        sm.add_command(label="Thêm mảnh cắt mẫu", command=self._add_sample_pieces)

        # Giai phap
        gm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Giải pháp mới nhất", menu=gm)
        gm.add_command(label="Chạy tối ưu hóa", command=self._run_optimization)

        # Tro giup
        hm = tk.Menu(mb, tearoff=0)
        mb.add_cascade(label="Trợ giúp", menu=hm)
        hm.add_command(label="Hướng dẫn sử dụng", command=self._show_help)
        hm.add_separator()
        hm.add_command(label="Về phần mềm",        command=self._about)

        # Shortcuts
        self.root.bind('<Control-n>', lambda e: self._new_project())
        self.root.bind('<Control-o>', lambda e: self._open_project())
        self.root.bind('<Control-s>', lambda e: self._save_project())

    # ══════════════════════════════════════════════════════════════════════════
    # MAIN LAYOUT
    # ══════════════════════════════════════════════════════════════════════════

    def _build_ui(self):
        paned = ttk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        # ── Left ─────────────────────────────────────────────────────────────
        left = tk.Frame(paned, width=410, bg='#f5f5f5')
        left.pack_propagate(False)
        paned.add(left, weight=0)

        # ── Right ─────────────────────────────────────────────────────────────
        right = tk.Frame(paned, bg='white')
        paned.add(right, weight=1)

        self._build_left(left)
        self._build_right(right)

    # ─────────────────────────────────────────────────────────────────────────
    # LEFT PANEL
    # ─────────────────────────────────────────────────────────────────────────

    def _build_left(self, parent):
        vp = ttk.PanedWindow(parent, orient=tk.VERTICAL)
        vp.pack(fill=tk.BOTH, expand=True)

        top = tk.Frame(vp, bg='#f5f5f5')
        bot = tk.Frame(vp, bg='#f5f5f5')
        vp.add(top, weight=1)
        vp.add(bot, weight=1)

        self._build_cut_pieces_panel(top)
        self._build_stock_panel(bot)

    # ── Cut Pieces Panel ──────────────────────────────────────────────────────

    def _build_cut_pieces_panel(self, parent):
        # Header bar
        hdr = tk.Frame(parent, bg='#2e7d32', height=26)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text="  MẢNH CẮT", font=('Segoe UI', 9, 'bold'),
                 bg='#2e7d32', fg='white').pack(side=tk.LEFT, pady=3)

        # Toolbar
        tb = tk.Frame(parent, bg='#eeeeee', relief=tk.GROOVE, bd=1)
        tb.pack(fill=tk.X)
        self._make_tb_btn(tb, "➕ Thêm",    self._add_cut_piece)
        self._make_tb_btn(tb, "✖ Xóa",     self._del_cut_piece)
        self._make_tb_sep(tb)
        self._make_tb_btn(tb, "📂 Mở",     self._open_project)
        self._make_tb_btn(tb, "💾 Lưu",    self._save_project)
        self._make_tb_sep(tb)
        self._make_tb_btn(tb, "📋 Nhập",   self._import_pieces_csv)
        self._make_tb_btn(tb, "🖨 In",     self._print_pieces)
        self._make_tb_btn(tb, "🗑 Xóa tất",self._clear_pieces)

        # Checkboxes row
        opts = tk.Frame(parent, bg='#f0f0f0')
        opts.pack(fill=tk.X, padx=4, pady=1)
        for t in ["Cột", "STT", "Thô gỗ", "Dài cạnh", "Mài"]:
            tk.Checkbutton(opts, text=t, font=('Segoe UI', 8),
                           bg='#f0f0f0').pack(side=tk.LEFT, padx=2)
        self._cb_customer = tk.BooleanVar(value=True)
        tk.Checkbutton(opts, text="Tên khách hàng",
                       variable=self._cb_customer, font=('Segoe UI', 8),
                       bg='#f0f0f0').pack(side=tk.LEFT, padx=2)

        # Table
        tf = tk.Frame(parent, bg='white')
        tf.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        cols = ('length','width','qty','material','rotate','label','customer')
        self.piece_tv = ttk.Treeview(tf, columns=cols, show='headings',
                                     selectmode='browse')
        defs = [
            ('length',   'Chiều dài',    65, tk.CENTER),
            ('width',    'Chiều rộng',   65, tk.CENTER),
            ('qty',      'Số lượng',     55, tk.CENTER),
            ('material', 'Vật liệu',     90, tk.W),
            ('rotate',   'Quay',         38, tk.CENTER),
            ('label',    'Nhãn',         48, tk.W),
            ('customer', 'Tên KH',       80, tk.W),
        ]
        for col, hd, w, anch in defs:
            self.piece_tv.heading(col, text=hd, anchor=tk.W)
            self.piece_tv.column(col, width=w, minwidth=25, anchor=anch)

        vsb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.piece_tv.yview)
        hsb = ttk.Scrollbar(tf, orient=tk.HORIZONTAL, command=self.piece_tv.xview)
        self.piece_tv.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        hsb.pack(side=tk.BOTTOM, fill=tk.X)
        self.piece_tv.pack(fill=tk.BOTH, expand=True)

        self.piece_tv.bind('<Double-1>', self._edit_cut_piece)
        self.piece_tv.bind('<Delete>',   lambda e: self._del_cut_piece())

        # Context menu
        ctx = tk.Menu(self.root, tearoff=0)
        ctx.add_command(label="Thêm mới", command=self._add_cut_piece)
        ctx.add_command(label="Sửa",      command=self._edit_cut_piece)
        ctx.add_command(label="Xóa",      command=self._del_cut_piece)
        ctx.add_separator()
        ctx.add_command(label="Xóa tất",  command=self._clear_pieces)
        self.piece_tv.bind('<Button-3>',
            lambda e: self._popup(ctx, e, self.piece_tv))

    # ── Stock Panel ────────────────────────────────────────────────────────────

    def _build_stock_panel(self, parent):
        # Header bar
        hdr = tk.Frame(parent, bg='#2e7d32', height=26)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)
        tk.Label(hdr, text="  TỒN KHO", font=('Segoe UI', 9, 'bold'),
                 bg='#2e7d32', fg='white').pack(side=tk.LEFT, pady=3)

        # Toolbar
        tb = tk.Frame(parent, bg='#eeeeee', relief=tk.GROOVE, bd=1)
        tb.pack(fill=tk.X)
        self._make_tb_btn(tb, "➕ Thêm",    self._add_stock)
        self._make_tb_btn(tb, "✖ Xóa",     self._del_stock)
        self._make_tb_sep(tb)
        self._make_tb_btn(tb, "📋 Nhập",   self._import_stock_csv)
        self._make_tb_btn(tb, "🖨 In",     self._print_stock)
        self._make_tb_sep(tb)
        self._make_tb_btn(tb, "↕ Sắp xếp", self._sort_stock)
        self._make_tb_btn(tb, "🗑 Xóa tất", self._clear_stock)

        # Checkboxes row
        opts = tk.Frame(parent, bg='#f0f0f0')
        opts.pack(fill=tk.X, padx=4, pady=1)
        for t in ["Cột", "STT", "Cắt bỏ", "Mức độ ưu tiên"]:
            tk.Checkbutton(opts, text=t, font=('Segoe UI', 8),
                           bg='#f0f0f0').pack(side=tk.LEFT, padx=2)

        # Table
        tf = tk.Frame(parent, bg='white')
        tf.pack(fill=tk.BOTH, expand=True, padx=2, pady=2)

        cols = ('length','width','qty','material','label','price')
        self.stock_tv = ttk.Treeview(tf, columns=cols, show='headings',
                                     selectmode='browse')
        self.stock_tv.tag_configure('row', background='#e8f5e9')
        defs = [
            ('length',   'Chiều dài',  65, tk.CENTER),
            ('width',    'Chiều rộng', 65, tk.CENTER),
            ('qty',      'Số lượng',   55, tk.CENTER),
            ('material', 'Vật liệu',  105, tk.W),
            ('label',    'Nhãn',       48, tk.W),
            ('price',    'Giá',        60, tk.CENTER),
        ]
        for col, hd, w, anch in defs:
            self.stock_tv.heading(col, text=hd, anchor=tk.W)
            self.stock_tv.column(col, width=w, minwidth=25, anchor=anch)

        vsb = ttk.Scrollbar(tf, orient=tk.VERTICAL, command=self.stock_tv.yview)
        self.stock_tv.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.stock_tv.pack(fill=tk.BOTH, expand=True)

        self.stock_tv.bind('<Double-1>', self._edit_stock)
        self.stock_tv.bind('<Delete>',   lambda e: self._del_stock())

        ctx = tk.Menu(self.root, tearoff=0)
        ctx.add_command(label="Thêm mới", command=self._add_stock)
        ctx.add_command(label="Sửa",      command=self._edit_stock)
        ctx.add_command(label="Xóa",      command=self._del_stock)
        ctx.add_separator()
        ctx.add_command(label="Xóa tất",  command=self._clear_stock)
        self.stock_tv.bind('<Button-3>',
            lambda e: self._popup(ctx, e, self.stock_tv))

    # ─────────────────────────────────────────────────────────────────────────
    # RIGHT PANEL
    # ─────────────────────────────────────────────────────────────────────────

    def _build_right(self, parent):
        # Top toolbar
        tb = tk.Frame(parent, bg='#f0f0f0', height=46, relief=tk.GROOVE, bd=1)
        tb.pack(fill=tk.X)
        tb.pack_propagate(False)

        # START button
        self.start_btn = tk.Button(tb, text="▶  Start",
            font=('Segoe UI', 10, 'bold'), bg='#43a047', fg='white',
            activebackground='#2e7d32', activeforeground='white',
            relief=tk.FLAT, cursor='hand2', padx=14, pady=6,
            command=self._run_optimization)
        self.start_btn.pack(side=tk.LEFT, padx=4, pady=4)

        # Other buttons
        right_btns = [
            ("✔ Chấp nhận", self._accept_results, '#1976D2'),
            ("💾 Lưu",       self._save_project,   '#546E7A'),
            ("📄 Lưu PDF",   self._export_pdf,     '#e53935'),
            ("🖨 In",        self._print_results,  '#546E7A'),
            ("📊 Bảng",      self._show_stats,     '#546E7A'),
            ("🏷 Nhãn dán",  self._show_labels,    '#546E7A'),
        ]
        for text, cmd, bg in right_btns:
            b = tk.Button(tb, text=text, command=cmd,
                          font=('Segoe UI', 9), bg=bg, fg='white',
                          activebackground='#333', activeforeground='white',
                          relief=tk.FLAT, cursor='hand2', padx=10, pady=6)
            b.pack(side=tk.LEFT, padx=2, pady=4)

        ttk.Separator(tb, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y,
                                                    padx=6, pady=4)

        # Board navigator
        nav = tk.Frame(tb, bg='#f0f0f0')
        nav.pack(side=tk.LEFT, padx=4)
        tk.Button(nav, text="◀", font=('Segoe UI', 11), relief=tk.FLAT,
                  bg='#f0f0f0', cursor='hand2',
                  command=self._prev_board).pack(side=tk.LEFT)
        self.board_lbl = tk.Label(nav, text="Tấm: 0 / 0",
                                  font=('Segoe UI', 9, 'bold'), bg='#f0f0f0', width=12)
        self.board_lbl.pack(side=tk.LEFT, padx=4)
        tk.Button(nav, text="▶", font=('Segoe UI', 11), relief=tk.FLAT,
                  bg='#f0f0f0', cursor='hand2',
                  command=self._next_board).pack(side=tk.LEFT)

        ttk.Separator(tb, orient=tk.VERTICAL).pack(side=tk.LEFT, fill=tk.Y,
                                                    padx=6, pady=4)

        # Zoom
        zf = tk.Frame(tb, bg='#f0f0f0')
        zf.pack(side=tk.LEFT, padx=4)
        tk.Label(zf, text="Zoom:", font=('Segoe UI', 8),
                 bg='#f0f0f0').pack(side=tk.LEFT)
        self.zoom_sc = ttk.Scale(zf, from_=0.15, to=3.0, value=1.0,
                                 orient=tk.HORIZONTAL, length=110,
                                 command=self._on_zoom_change)
        self.zoom_sc.pack(side=tk.LEFT, padx=3)
        self.zoom_lbl = tk.Label(zf, text="100%", font=('Segoe UI', 8),
                                 bg='#f0f0f0', width=5)
        self.zoom_lbl.pack(side=tk.LEFT)

        # Stats line (right side)
        self.stats_lbl = tk.Label(tb, text="", font=('Segoe UI', 9, 'bold'),
                                  bg='#f0f0f0', fg='#1565C0')
        self.stats_lbl.pack(side=tk.RIGHT, padx=12)

        # ── Content: canvas + info sidebar ──────────────────────────────────
        content = tk.Frame(parent, bg='white')
        content.pack(fill=tk.BOTH, expand=True)

        # Canvas (scrollable)
        cf = tk.Frame(content, bg='#9e9e9e', relief=tk.SUNKEN, bd=1)
        cf.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)

        self.canvas = tk.Canvas(cf, bg='#cfcfcf', cursor='crosshair',
                                highlightthickness=0)
        csb_v = ttk.Scrollbar(cf, orient=tk.VERTICAL, command=self.canvas.yview)
        csb_h = ttk.Scrollbar(cf, orient=tk.HORIZONTAL, command=self.canvas.xview)
        self.canvas.configure(yscrollcommand=csb_v.set, xscrollcommand=csb_h.set)
        csb_v.pack(side=tk.RIGHT, fill=tk.Y)
        csb_h.pack(side=tk.BOTTOM, fill=tk.X)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # Sidebar info
        sb = tk.Frame(content, bg='#fafafa', width=195, relief=tk.RIDGE, bd=1)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        sb.pack_propagate(False)
        self._build_sidebar(sb)

        self.canvas.bind('<Configure>',   self._on_canvas_resize)
        self.canvas.bind('<MouseWheel>',  self._on_mousewheel)

    def _build_sidebar(self, parent):
        tk.Label(parent, text=" THÔNG TIN TẤM",
                 font=('Segoe UI', 9, 'bold'),
                 bg='#2e7d32', fg='white').pack(fill=tk.X, pady=0)

        self.info_txt = tk.Text(parent, font=('Segoe UI', 9), bg='#fafafa',
                                fg='#333', relief=tk.FLAT, wrap=tk.WORD,
                                state=tk.DISABLED, padx=6, pady=4)
        self.info_txt.pack(fill=tk.BOTH, expand=True)

        ttk.Separator(parent, orient=tk.HORIZONTAL).pack(fill=tk.X, pady=2)

        tk.Label(parent, text=" THỐNG KÊ TỔNG",
                 font=('Segoe UI', 9, 'bold'),
                 bg='#1565C0', fg='white').pack(fill=tk.X)

        self.summary_txt = tk.Text(parent, font=('Segoe UI', 9), bg='#fafafa',
                                   fg='#333', relief=tk.FLAT, wrap=tk.WORD,
                                   state=tk.DISABLED, padx=6, pady=4, height=9)
        self.summary_txt.pack(fill=tk.X)

    # ── Toolbar helpers ────────────────────────────────────────────────────────

    def _make_tb_btn(self, parent, text, cmd):
        b = tk.Button(parent, text=text, command=cmd,
                      font=('Segoe UI', 8), relief=tk.FLAT,
                      bg='#eeeeee', cursor='hand2', padx=5, pady=3)
        b.pack(side=tk.LEFT, padx=1, pady=1)
        b.bind('<Enter>', lambda e, w=b: w.config(bg='#d6d6d6'))
        b.bind('<Leave>', lambda e, w=b: w.config(bg='#eeeeee'))

    def _make_tb_sep(self, parent):
        ttk.Separator(parent, orient=tk.VERTICAL).pack(
            side=tk.LEFT, fill=tk.Y, padx=3, pady=2)

    def _popup(self, menu, event, tv):
        row = tv.identify_row(event.y)
        if row:
            tv.selection_set(row)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    # ══════════════════════════════════════════════════════════════════════════
    # TABLE REFRESH
    # ══════════════════════════════════════════════════════════════════════════

    def _refresh_piece_table(self):
        for r in self.piece_tv.get_children():
            self.piece_tv.delete(r)
        for p in self.cut_pieces:
            self.piece_tv.insert('', 'end', values=(
                int(p.length), int(p.width), p.quantity,
                p.material,
                "✔" if p.rotatable else "✖",
                p.label, p.customer
            ))

    def _refresh_stock_table(self):
        for r in self.stock_tv.get_children():
            self.stock_tv.delete(r)
        for b in self.stock_boards:
            self.stock_tv.insert('', 'end', tags=('row',), values=(
                int(b.length), int(b.width), b.quantity,
                b.material, b.label, int(b.price)
            ))

    # ══════════════════════════════════════════════════════════════════════════
    # CUT PIECE CRUD
    # ══════════════════════════════════════════════════════════════════════════

    def _add_cut_piece(self):
        self._piece_dialog()

    def _edit_cut_piece(self, event=None):
        sel = self.piece_tv.selection()
        if sel:
            self._piece_dialog(self.piece_tv.index(sel[0]))

    def _del_cut_piece(self):
        sel = self.piece_tv.selection()
        if sel:
            idx = self.piece_tv.index(sel[0])
            del self.cut_pieces[idx]
            self._refresh_piece_table()

    def _clear_pieces(self):
        if messagebox.askyesno("Xác nhận", "Xóa tất cả mảnh cắt?"):
            self.cut_pieces.clear()
            self._refresh_piece_table()

    def _print_pieces(self):
        messagebox.showinfo("In mảnh cắt",
            f"Tổng {len(self.cut_pieces)} loại mảnh, "
            f"{sum(p.quantity for p in self.cut_pieces)} chiếc.")

    def _piece_dialog(self, edit_idx=None):
        is_edit = edit_idx is not None
        piece   = self.cut_pieces[edit_idx] if is_edit else None

        dlg = tk.Toplevel(self.root)
        dlg.title("Sửa mảnh cắt" if is_edit else "Thêm mảnh cắt")
        dlg.geometry("370x340")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        self._center(dlg, 370, 340)

        frm = tk.Frame(dlg, padx=14, pady=10)
        frm.pack(fill=tk.BOTH, expand=True)

        specs = [
            ("Chiều dài (mm):", 'L', str(int(piece.length))   if piece else ""),
            ("Chiều rộng (mm):", 'W', str(int(piece.width))   if piece else ""),
            ("Số lượng:",       'Q', str(piece.quantity)       if piece else "1"),
            ("Vật liệu:",       'M', piece.material            if piece else ""),
            ("Nhãn:",           'N', piece.label               if piece else ""),
            ("Tên khách hàng:", 'C', piece.customer            if piece else ""),
        ]
        entries = {}
        for i, (lbl, key, val) in enumerate(specs):
            tk.Label(frm, text=lbl, font=('Segoe UI', 9),
                     anchor=tk.W).grid(row=i, column=0, sticky=tk.W, pady=3, padx=(0,8))
            e = ttk.Entry(frm, font=('Segoe UI', 9), width=24)
            e.insert(0, val)
            e.grid(row=i, column=1, sticky=tk.EW, pady=3)
            entries[key] = e

        rot_var = tk.BooleanVar(value=piece.rotatable if piece else True)
        tk.Checkbutton(frm, text="Cho phép xoay 90°", variable=rot_var,
                       font=('Segoe UI', 9)).grid(
            row=len(specs), column=0, columnspan=2, sticky=tk.W, pady=5)
        frm.columnconfigure(1, weight=1)

        def ok():
            try:
                L = float(entries['L'].get()); W = float(entries['W'].get())
                Q = int(entries['Q'].get())
                if L <= 0 or W <= 0 or Q <= 0: raise ValueError
            except ValueError:
                messagebox.showerror("Lỗi", "Nhập số hợp lệ (> 0)!", parent=dlg); return
            np_ = CutPiece(L, W, Q, entries['M'].get(), rot_var.get(),
                           entries['N'].get(), entries['C'].get())
            if is_edit:
                self.cut_pieces[edit_idx] = np_
            else:
                self.cut_pieces.append(np_)
            self._refresh_piece_table()
            dlg.destroy()

        bf = tk.Frame(dlg); bf.pack(fill=tk.X, padx=14, pady=8)
        ttk.Button(bf, text="OK",  command=ok,          width=10).pack(side=tk.RIGHT, padx=4)
        ttk.Button(bf, text="Hủy", command=dlg.destroy, width=10).pack(side=tk.RIGHT)
        entries['L'].focus_set()
        dlg.bind('<Return>', lambda e: ok())
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    # ══════════════════════════════════════════════════════════════════════════
    # STOCK BOARD CRUD
    # ══════════════════════════════════════════════════════════════════════════

    def _add_stock(self):
        self._stock_dialog()

    def _edit_stock(self, event=None):
        sel = self.stock_tv.selection()
        if sel:
            self._stock_dialog(self.stock_tv.index(sel[0]))

    def _del_stock(self):
        sel = self.stock_tv.selection()
        if sel:
            idx = self.stock_tv.index(sel[0])
            del self.stock_boards[idx]
            self._refresh_stock_table()

    def _clear_stock(self):
        if messagebox.askyesno("Xác nhận", "Xóa toàn bộ tồn kho?"):
            self.stock_boards.clear()
            self._refresh_stock_table()

    def _sort_stock(self):
        self.stock_boards.sort(key=lambda b: b.length * b.width, reverse=True)
        self._refresh_stock_table()

    def _print_stock(self):
        messagebox.showinfo("In tồn kho",
            f"Kho có {len(self.stock_boards)} loại tấm, "
            f"tổng {sum(b.quantity for b in self.stock_boards)} tấm.")

    def _stock_dialog(self, edit_idx=None):
        is_edit = edit_idx is not None
        board   = self.stock_boards[edit_idx] if is_edit else None

        dlg = tk.Toplevel(self.root)
        dlg.title("Sửa tấm ván" if is_edit else "Thêm tấm ván")
        dlg.geometry("370x320")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        self._center(dlg, 370, 320)

        frm = tk.Frame(dlg, padx=14, pady=10)
        frm.pack(fill=tk.BOTH, expand=True)

        specs = [
            ("Chiều dài (mm):", 'L', str(int(board.length))  if board else "2440"),
            ("Chiều rộng (mm):", 'W', str(int(board.width))  if board else "1830"),
            ("Số lượng:",       'Q', str(board.quantity)      if board else "100"),
            ("Vật liệu:",       'M', board.material           if board else "Compact 1400"),
            ("Nhãn:",           'N', board.label              if board else ""),
            ("Giá (VNĐ):",      'P', str(int(board.price))   if board else "0"),
        ]
        entries = {}
        for i, (lbl, key, val) in enumerate(specs):
            tk.Label(frm, text=lbl, font=('Segoe UI', 9),
                     anchor=tk.W).grid(row=i, column=0, sticky=tk.W, pady=3, padx=(0,8))
            e = ttk.Entry(frm, font=('Segoe UI', 9), width=24)
            e.insert(0, val)
            e.grid(row=i, column=1, sticky=tk.EW, pady=3)
            entries[key] = e
        frm.columnconfigure(1, weight=1)

        def ok():
            try:
                L = float(entries['L'].get()); W = float(entries['W'].get())
                Q = int(entries['Q'].get());   P = float(entries['P'].get() or '0')
                if L <= 0 or W <= 0 or Q <= 0: raise ValueError
            except ValueError:
                messagebox.showerror("Lỗi", "Nhập số hợp lệ (> 0)!", parent=dlg); return
            nb = StockBoard(L, W, Q, entries['M'].get(), entries['N'].get(), P)
            if is_edit:
                self.stock_boards[edit_idx] = nb
            else:
                self.stock_boards.append(nb)
            self._refresh_stock_table()
            dlg.destroy()

        bf = tk.Frame(dlg); bf.pack(fill=tk.X, padx=14, pady=8)
        ttk.Button(bf, text="OK",  command=ok,          width=10).pack(side=tk.RIGHT, padx=4)
        ttk.Button(bf, text="Hủy", command=dlg.destroy, width=10).pack(side=tk.RIGHT)
        entries['L'].focus_set()
        dlg.bind('<Return>', lambda e: ok())
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    # ══════════════════════════════════════════════════════════════════════════
    # OPTIMIZATION
    # ══════════════════════════════════════════════════════════════════════════

    def _run_optimization(self):
        if not self.cut_pieces:
            messagebox.showwarning("Cảnh báo",
                "Chưa có mảnh cắt!\nVui lòng thêm mảnh cắt vào bảng MẢNH CẮT.")
            return
        if not self.stock_boards:
            messagebox.showwarning("Cảnh báo",
                "Kho tấm ván trống!\nVui lòng thêm tấm ván vào TỒN KHO.")
            return

        # ── Progress dialog ──────────────────────────────────────────────────
        prog_dlg = tk.Toplevel(self.root)
        prog_dlg.title("Đang tính toán...")
        prog_dlg.geometry("360x110")
        prog_dlg.resizable(False, False)
        prog_dlg.transient(self.root)
        prog_dlg.grab_set()
        self._center(prog_dlg, 360, 110)

        tk.Label(prog_dlg, text="Đang tối ưu hóa bố cục cắt...",
                 font=('Segoe UI', 10, 'bold')).pack(pady=(12, 4))
        prog_lbl = tk.Label(prog_dlg, text="Khởi động...",
                            font=('Segoe UI', 9), fg='#555')
        prog_lbl.pack()
        prog_bar = ttk.Progressbar(prog_dlg, length=320, mode='determinate',
                                   maximum=len(_STRATEGIES))
        prog_bar.pack(pady=8)

        def progress_cb(i, total, name):
            prog_bar['value'] = i
            prog_lbl.config(text=f"Chiến lược {i+1}/{total}: {name}")
            prog_dlg.update()

        self.start_btn.config(text="⏳", state=tk.DISABLED)
        self.root.update()

        try:
            self.cutting_results = optimize_cutting(
                self.cut_pieces, self.stock_boards,
                self.blade_thickness.get(),
                progress_cb=progress_cb)
            self.current_board_view = 0
            self._refresh_view()
            self._refresh_summary()
        except Exception as ex:
            messagebox.showerror("Lỗi tính toán", str(ex))
            return
        finally:
            self.start_btn.config(text="▶  Start", state=tk.NORMAL)
            prog_dlg.destroy()

        # ── Auto-prompt PDF save ─────────────────────────────────────────────
        if self.cutting_results:
            n   = len(self.cutting_results)
            ans = messagebox.askyesno(
                "Lưu PDF",
                f"Tính toán hoàn tất! ({n} tấm ván)\n\n"
                "Bạn có muốn lưu sơ đồ cắt ra file PDF không?")
            if ans:
                self._export_pdf()

    # ══════════════════════════════════════════════════════════════════════════
    # CANVAS / VISUALIZATION
    # ══════════════════════════════════════════════════════════════════════════

    def _update_canvas_placeholder(self):
        self.canvas.delete('all')
        cw = self.canvas.winfo_width()  or 800
        ch = self.canvas.winfo_height() or 550
        self.canvas.create_rectangle(0, 0, cw, ch, fill='#cfcfcf', outline='')
        self.canvas.create_text(cw//2, ch//2,
            text="Nhấn  ▶ Start  để bắt đầu tính toán",
            font=('Segoe UI', 14), fill='#888', justify=tk.CENTER)

    def _refresh_view(self):
        n = len(self.cutting_results)
        idx = max(0, min(self.current_board_view, n - 1))
        self.current_board_view = idx
        self.board_lbl.config(text=f"Tấm: {idx+1 if n else 0} / {n}")

        if not n:
            self._update_canvas_placeholder()
            self._set_info_text(None)
            return

        result = self.cutting_results[idx]
        self._draw_result(result)
        self._set_info_text(result)

    def _prev_board(self):
        if self.current_board_view > 0:
            self.current_board_view -= 1
            self._refresh_view()

    def _next_board(self):
        if self.current_board_view < len(self.cutting_results) - 1:
            self.current_board_view += 1
            self._refresh_view()

    def _on_zoom_change(self, val):
        self.zoom_value = float(val)
        self.zoom_lbl.config(text=f"{int(self.zoom_value*100)}%")
        if self.cutting_results:
            self._refresh_view()

    def _on_canvas_resize(self, event):
        if self.cutting_results:
            self._refresh_view()
        else:
            self._update_canvas_placeholder()

    def _on_mousewheel(self, event):
        delta = 1.1 if event.delta > 0 else 0.9
        new_val = max(0.15, min(3.0, self.zoom_value * delta))
        self.zoom_value = new_val
        self.zoom_sc.set(new_val)
        self.zoom_lbl.config(text=f"{int(new_val*100)}%")
        if self.cutting_results:
            self._refresh_view()

    # ─────────────────────────────────────────────────────────────────────────

    def _draw_result(self, result: CuttingResult):
        self.canvas.delete('all')

        cw = self.canvas.winfo_width()  or 800
        ch = self.canvas.winfo_height() or 550

        bw, bh = result.board.length, result.board.width
        margin = 58
        sc = min((cw - 2*margin) / bw, (ch - 2*margin) / bh) * self.zoom_value

        ox = (cw - bw * sc) / 2
        oy = (ch - bh * sc) / 2

        # ── background ───────────────────────────────────────────────────────
        self.canvas.create_rectangle(0, 0, cw, ch, fill='#90a4ae', outline='')

        # shadow
        self.canvas.create_rectangle(ox+4, oy+4,
            ox+bw*sc+4, oy+bh*sc+4, fill='#607d8b', outline='')

        # board base (waste area = light cream)
        self.canvas.create_rectangle(ox, oy, ox+bw*sc, oy+bh*sc,
            fill='#fff8e1', outline='#37474f', width=2)

        # ── pieces ────────────────────────────────────────────────────────────
        for placed in result.placed_pieces:
            cidx  = placed.piece_index % len(PIECE_COLORS)
            color = PIECE_COLORS[cidx]
            px = ox + placed.x * sc
            py = oy + placed.y * sc
            pw = placed.w * sc
            ph = placed.h * sc

            self.canvas.create_rectangle(px, py, px+pw, py+ph,
                fill=color, outline='#263238', width=1)

            # diagonal stripe for rotated pieces
            if placed.rotated:
                self.canvas.create_line(
                    px+2, py+2, px+pw-2, py+ph-2,
                    fill='#00000033', width=1, dash=(3, 3))

            # labels
            if pw > 26 and ph > 14:
                fsize = max(6, min(10, int(min(pw, ph) / 8)))
                lbl   = f"{int(placed.w)}×{int(placed.h)}"
                if placed.rotated: lbl += " ↺"
                self.canvas.create_text(
                    px + pw/2, py + ph/2,
                    text=lbl,
                    font=('Segoe UI', fsize, 'bold'),
                    fill='#0d47a1')
                sub = placed.piece.label or placed.piece.customer
                if sub and ph > fsize * 3:
                    self.canvas.create_text(
                        px + pw/2, py + ph/2 + fsize + 2,
                        text=sub,
                        font=('Segoe UI', max(6, fsize - 1)),
                        fill='#37474f')

        # ── cut lines (dashed, on top of pieces) ─────────────────────────────
        cut_xs = sorted({p.x for p in result.placed_pieces}
                        | {p.x + p.w for p in result.placed_pieces})
        cut_ys = sorted({p.y for p in result.placed_pieces}
                        | {p.y + p.h for p in result.placed_pieces})

        for x in cut_xs:
            if 0 < x < bw:
                lx = ox + x * sc
                self.canvas.create_line(lx, oy, lx, oy + bh*sc,
                    fill='#455a64', width=1, dash=(5, 3))
        for y in cut_ys:
            if 0 < y < bh:
                ly = oy + y * sc
                self.canvas.create_line(ox, ly, ox + bw*sc, ly,
                    fill='#455a64', width=1, dash=(5, 3))

        # ── board border (over everything) ────────────────────────────────────
        self.canvas.create_rectangle(ox, oy, ox+bw*sc, oy+bh*sc,
            outline='#263238', width=2, fill='')

        # ── dimension arrows ──────────────────────────────────────────────────
        aw, ah = bw*sc, bh*sc
        self.canvas.create_line(ox, oy-12, ox+aw, oy-12,
            fill='#222', width=1, arrow=tk.BOTH)
        self.canvas.create_text(ox+aw/2, oy-20,
            text=f"{int(bw)} mm", font=('Segoe UI', 8, 'bold'), fill='#222')
        self.canvas.create_line(ox-12, oy, ox-12, oy+ah,
            fill='#222', width=1, arrow=tk.BOTH)
        self.canvas.create_text(ox-24, oy+ah/2,
            text=f"{int(bh)}", font=('Segoe UI', 8, 'bold'), fill='#222', angle=90)

        # ── usage bar ─────────────────────────────────────────────────────────
        util = result.utilization
        bx   = margin; by = ch - 20; blen = cw - 2*margin
        self.canvas.create_rectangle(bx, by, bx+blen, by+12,
            fill='#e0e0e0', outline='#bbb')
        bar_col = '#43a047' if util >= 0.70 else ('#fb8c00' if util >= 0.50 else '#e53935')
        self.canvas.create_rectangle(bx, by, bx + blen*util, by+12,
            fill=bar_col, outline='')
        self.canvas.create_text(bx + blen/2, by + 6,
            text=f"{util*100:.1f}% sử dụng  —  {(1-util)*100:.1f}% lãng phí  "
                 f"—  {len(result.placed_pieces)} mảnh",
            font=('Segoe UI', 7, 'bold'), fill='#111')

        # ── title bar (top) ───────────────────────────────────────────────────
        view_no = self.current_board_view + 1
        n_total = len(self.cutting_results)
        self.canvas.create_rectangle(0, 0, cw, 24, fill='#263238', outline='')
        self.canvas.create_text(cw/2, 12,
            text=(f"Tấm {view_no}/{n_total}  |  "
                  f"{int(bw)}×{int(bh)} mm  |  {result.board.material}  |  "
                  f"{len(result.placed_pieces)} mảnh"),
            font=('Segoe UI', 9, 'bold'), fill='white')

        self.canvas.config(scrollregion=(0, 0, cw, ch))

    # ─────────────────────────────────────────────────────────────────────────

    def _set_info_text(self, result: Optional[CuttingResult]):
        self.info_txt.config(state=tk.NORMAL)
        self.info_txt.delete('1.0', tk.END)
        if result:
            b       = result.board
            view_no = self.current_board_view + 1
            n_total = len(self.cutting_results)
            lines = [
                f"Tấm ván #{view_no} / {n_total}",
                f"{'─'*22}",
                f"Kích thước : {int(b.length)} × {int(b.width)} mm",
                f"Vật liệu   : {b.material}",
                f"Số mảnh    : {len(result.placed_pieces)}",
                f"Sử dụng    : {result.utilization*100:.1f}%",
                f"Lãng phí   : {(1-result.utilization)*100:.1f}%",
                f"",
                f"DANH SÁCH MẢNH:",
                f"{'─'*22}",
            ]
            for i, p in enumerate(result.placed_pieces, 1):
                rot = " ↺" if p.rotated else "  "
                lines.append(f"{i:>3}. {int(p.w):>4}×{int(p.h):<4}{rot}"
                             f" @({int(p.x)},{int(p.y)})")
            self.info_txt.insert(tk.END, "\n".join(lines))
        else:
            self.info_txt.insert(tk.END, "(Chưa có kết quả)")
        self.info_txt.config(state=tk.DISABLED)

    def _refresh_summary(self):
        rs = self.cutting_results
        self.summary_txt.config(state=tk.NORMAL)
        self.summary_txt.delete('1.0', tk.END)

        if not rs:
            self.summary_txt.insert(tk.END, "Chưa có kết quả")
        else:
            n_boards  = len(rs)
            n_placed  = sum(len(r.placed_pieces) for r in rs)
            n_total   = sum(p.quantity for p in self.cut_pieces)
            t_area    = sum(r.area_total for r in rs)
            u_area    = sum(r.area_used  for r in rs)
            util_avg  = u_area / t_area * 100 if t_area else 0
            waste_m2  = (t_area - u_area) / 1_000_000

            lines = [
                f"Tấm đã dùng : {n_boards}",
                f"Mảnh đã cắt : {n_placed} / {n_total}",
                f"",
                f"Sử dụng TB  : {util_avg:.1f}%",
                f"Lãng phí TB : {100-util_avg:.1f}%",
                f"Lãng phí    : {waste_m2:.3f} m²",
            ]
            if n_placed < n_total:
                lines.append(f"")
                lines.append(f"⚠ Còn {n_total-n_placed} mảnh chưa cắt!")
                lines.append(f"  (Thiếu tấm ván trong kho)")

            self.summary_txt.insert(tk.END, "\n".join(lines))
            self.stats_lbl.config(
                text=f"✔ {n_boards} tấm  |  {n_placed}/{n_total} mảnh  |  {util_avg:.0f}% sử dụng")

        self.summary_txt.config(state=tk.DISABLED)

    # ══════════════════════════════════════════════════════════════════════════
    # IMPORT / EXPORT
    # ══════════════════════════════════════════════════════════════════════════

    def _import_pieces_csv(self):
        path = filedialog.askopenfilename(
            title="Nhập mảnh cắt từ CSV",
            filetypes=[("CSV", "*.csv"), ("Text", "*.txt"), ("All", "*.*")])
        if not path: return
        try:
            n = 0
            with open(path, encoding='utf-8-sig') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'): continue
                    p = [x.strip() for x in line.split(',')]
                    if len(p) >= 2:
                        try:
                            self.cut_pieces.append(CutPiece(
                                length=float(p[0]), width=float(p[1]),
                                quantity=int(p[2]) if len(p)>2 else 1,
                                material=p[3] if len(p)>3 else "",
                                label=p[4]    if len(p)>4 else "",
                                customer=p[5] if len(p)>5 else ""))
                            n += 1
                        except: pass
            self._refresh_piece_table()
            messagebox.showinfo("Nhập CSV", f"Đã nhập {n} mảnh cắt!")
        except Exception as ex:
            messagebox.showerror("Lỗi", str(ex))

    def _import_stock_csv(self):
        path = filedialog.askopenfilename(
            title="Nhập tồn kho từ CSV",
            filetypes=[("CSV", "*.csv"), ("All", "*.*")])
        if not path: return
        try:
            n = 0
            with open(path, encoding='utf-8-sig') as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'): continue
                    p = [x.strip() for x in line.split(',')]
                    if len(p) >= 2:
                        try:
                            self.stock_boards.append(StockBoard(
                                length=float(p[0]), width=float(p[1]),
                                quantity=int(p[2])   if len(p)>2 else 1,
                                material=p[3]        if len(p)>3 else "",
                                price=float(p[4])    if len(p)>4 else 0))
                            n += 1
                        except: pass
            self._refresh_stock_table()
            messagebox.showinfo("Nhập CSV", f"Đã nhập {n} tấm ván!")
        except Exception as ex:
            messagebox.showerror("Lỗi", str(ex))

    def _export_report(self):
        if not self.cutting_results:
            messagebox.showwarning("Cảnh báo", "Chưa có kết quả. Hãy chạy START trước!")
            return
        path = filedialog.asksaveasfilename(
            title="Xuất báo cáo",
            defaultextension=".txt",
            filetypes=[("Text", "*.txt"), ("CSV", "*.csv"), ("All", "*.*")])
        if not path: return
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write("=" * 62 + "\n")
                f.write("       BÁO CÁO TỐI ƯU HÓA CẮT VÁN MDF\n")
                f.write("=" * 62 + "\n\n")
                n_boards = len(self.cutting_results)
                n_placed = sum(len(r.placed_pieces) for r in self.cutting_results)
                n_total  = sum(p.quantity for p in self.cut_pieces)
                f.write(f"Tổng tấm ván đã dùng : {n_boards}\n")
                f.write(f"Tổng mảnh đã cắt     : {n_placed} / {n_total}\n\n")
                for r in self.cutting_results:
                    f.write(f"\n{'─'*62}\n")
                    f.write(f"TẤM #{r.board_num}  |  "
                            f"{int(r.board.length)}×{int(r.board.width)} mm  |  "
                            f"{r.board.material}\n")
                    f.write(f"Sử dụng: {r.utilization*100:.1f}%   "
                            f"Lãng phí: {(1-r.utilization)*100:.1f}%\n")
                    f.write(f"{'STT':<5} {'Dài':>6} {'Rộng':>6} "
                            f"{'X':>6} {'Y':>6} {'Xoay':<5}\n")
                    for i, p in enumerate(r.placed_pieces, 1):
                        f.write(f"{i:<5} {int(p.w):>6} {int(p.h):>6} "
                                f"{int(p.x):>6} {int(p.y):>6} "
                                f"{'Có' if p.rotated else 'Không':<5}\n")
            messagebox.showinfo("Xuất báo cáo", f"Đã lưu:\n{path}")
        except Exception as ex:
            messagebox.showerror("Lỗi", str(ex))

    # ══════════════════════════════════════════════════════════════════════════
    # PROJECT SAVE / LOAD
    # ══════════════════════════════════════════════════════════════════════════

    def _new_project(self):
        if messagebox.askyesno("Dự án mới", "Tạo dự án mới?\nDữ liệu hiện tại sẽ bị xóa."):
            self.cut_pieces.clear()
            self.stock_boards.clear()
            self.cutting_results.clear()
            self.project_file = None
            self._refresh_piece_table()
            self._refresh_stock_table()
            self._update_canvas_placeholder()
            self.root.title(self.APP_TITLE + " [Chua dang ky]")

    def _save_project(self):
        if self.project_file:
            self._write_project(self.project_file)
        else:
            self._save_project_as()

    def _save_project_as(self):
        path = filedialog.asksaveasfilename(
            title="Lưu dự án",
            defaultextension=".json",
            filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if path:
            self.project_file = path
            self._write_project(path)

    def _write_project(self, path):
        try:
            data = {
                'cut_pieces': [vars(p) for p in self.cut_pieces],
                'stock_boards': [
                    {'length':b.length,'width':b.width,'quantity':b.quantity,
                     'material':b.material,'label':b.label,'price':b.price,
                     'cut_away':b.cut_away,'priority':b.priority}
                    for b in self.stock_boards],
                'blade_thickness': self.blade_thickness.get()
            }
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            name = os.path.basename(path)
            self.root.title(f"{self.APP_TITLE} — {name}")
            messagebox.showinfo("Lưu", "Đã lưu dự án thành công!")
        except Exception as ex:
            messagebox.showerror("Lỗi lưu", str(ex))

    def _open_project(self):
        path = filedialog.askopenfilename(
            title="Mở dự án",
            filetypes=[("JSON", "*.json"), ("All", "*.*")])
        if not path: return
        try:
            with open(path, encoding='utf-8') as f:
                data = json.load(f)
            self.cut_pieces   = [CutPiece(**p)   for p in data.get('cut_pieces',   [])]
            self.stock_boards = [StockBoard(**b)  for b in data.get('stock_boards', [])]
            self.blade_thickness.set(data.get('blade_thickness', 3.0))
            self.cutting_results.clear()
            self.project_file = path
            self._refresh_piece_table()
            self._refresh_stock_table()
            self._update_canvas_placeholder()
            self.root.title(f"{self.APP_TITLE} — {os.path.basename(path)}")
        except Exception as ex:
            messagebox.showerror("Lỗi mở file", str(ex))

    # ══════════════════════════════════════════════════════════════════════════
    # SETTINGS & MISC
    # ══════════════════════════════════════════════════════════════════════════

    def _show_settings(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Cài đặt cắt")
        dlg.geometry("340x200")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        self._center(dlg, 340, 200)

        frm = tk.Frame(dlg, padx=16, pady=14)
        frm.pack(fill=tk.BOTH, expand=True)

        tk.Label(frm, text="Chiều dày lưỡi cắt (mm):",
                 font=('Segoe UI', 9)).grid(row=0, column=0, sticky=tk.W, pady=6)
        e = ttk.Entry(frm, width=10, font=('Segoe UI', 9))
        e.insert(0, str(self.blade_thickness.get()))
        e.grid(row=0, column=1, sticky=tk.W, padx=8)

        tk.Label(frm, text="(Thường là 3 mm cho lưỡi cưa circular)",
                 font=('Segoe UI', 8), fg='#666').grid(row=1, column=0,
                 columnspan=2, sticky=tk.W, pady=2)

        def apply():
            try:
                v = float(e.get())
                if v < 0: raise ValueError
                self.blade_thickness.set(v)
                dlg.destroy()
            except ValueError:
                messagebox.showerror("Lỗi", "Nhập số >= 0!", parent=dlg)

        bf = tk.Frame(dlg); bf.pack(fill=tk.X, padx=16, pady=8)
        ttk.Button(bf, text="OK",  command=apply,       width=10).pack(side=tk.RIGHT, padx=4)
        ttk.Button(bf, text="Hủy", command=dlg.destroy, width=10).pack(side=tk.RIGHT)

    def _export_pdf(self):
        """Xuất tất cả sơ đồ cắt ra một file PDF."""
        if not self.cutting_results:
            messagebox.showwarning("Cảnh báo", "Chưa có kết quả!\nHãy nhấn Start trước.")
            return

        # Đề xuất tên file dựa trên project hoặc ngày giờ
        import time
        default_name = (
            os.path.splitext(os.path.basename(self.project_file))[0]
            if self.project_file
            else f"cat_van_{time.strftime('%Y%m%d_%H%M%S')}"
        )

        path = filedialog.asksaveasfilename(
            title="Lưu sơ đồ cắt PDF",
            initialfile=default_name + ".pdf",
            defaultextension=".pdf",
            filetypes=[("PDF files", "*.pdf"), ("All files", "*.*")])
        if not path:
            return

        try:
            pdf = PDFWriter()
            n   = len(self.cutting_results)

            for i, result in enumerate(self.cutting_results, 1):
                pdf.add_board_page(result, i, n, self.cut_pieces)

            pdf.add_summary_page(self.cutting_results, self.cut_pieces)
            pdf.write(path)

            # Auto-open the PDF
            import subprocess, sys
            messagebox.showinfo("Xuất PDF thành công",
                f"Đã lưu {n} trang sơ đồ cắt:\n{path}")
            try:
                if sys.platform == 'win32':
                    os.startfile(path)
                elif sys.platform == 'darwin':
                    subprocess.call(['open', path])
                else:
                    subprocess.call(['xdg-open', path])
            except Exception:
                pass  # viewer not available, that's OK

        except Exception as ex:
            messagebox.showerror("Lỗi xuất PDF", str(ex))

    def _accept_results(self):
        if not self.cutting_results:
            messagebox.showwarning("Cảnh báo", "Chưa có kết quả!"); return
        messagebox.showinfo("Chấp nhận", "Kết quả đã được chấp nhận!\n"
                            "Bạn có thể lưu hoặc xuất báo cáo.")

    def _print_results(self):
        if not self.cutting_results:
            messagebox.showwarning("Cảnh báo", "Chưa có kết quả!"); return
        self._export_report()

    def _show_stats(self):
        if not self.cutting_results:
            messagebox.showwarning("Cảnh báo", "Chưa có kết quả!"); return

        dlg = tk.Toplevel(self.root)
        dlg.title("Bảng thống kê")
        dlg.geometry("720x420")
        dlg.transient(self.root)
        self._center(dlg, 720, 420)

        frm = tk.Frame(dlg); frm.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        tv = ttk.Treeview(frm,
            columns=('no','size','mat','pieces','used_pct','waste_pct','waste_m2'),
            show='headings')
        defs = [
            ('no',       'Tấm #',      55, tk.CENTER),
            ('size',     'Kích thước', 130, tk.CENTER),
            ('mat',      'Vật liệu',   130, tk.W),
            ('pieces',   'Số mảnh',     70, tk.CENTER),
            ('used_pct', 'Sử dụng',     80, tk.CENTER),
            ('waste_pct','Lãng phí',    80, tk.CENTER),
            ('waste_m2', 'Lãng phí m²', 90, tk.CENTER),
        ]
        for col, hd, w, anch in defs:
            tv.heading(col, text=hd); tv.column(col, width=w, anchor=anch)

        for r in self.cutting_results:
            wm2 = (r.area_total - r.area_used) / 1_000_000
            tv.insert('', 'end', values=(
                f"#{r.board_num}",
                f"{int(r.board.length)}×{int(r.board.width)}",
                r.board.material,
                len(r.placed_pieces),
                f"{r.utilization*100:.1f}%",
                f"{(1-r.utilization)*100:.1f}%",
                f"{wm2:.4f}"))

        vsb = ttk.Scrollbar(frm, orient=tk.VERTICAL, command=tv.yview)
        tv.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        tv.pack(fill=tk.BOTH, expand=True)

        ttk.Button(dlg, text="Xuất báo cáo...",
                   command=self._export_report).pack(side=tk.LEFT, padx=8, pady=6)
        ttk.Button(dlg, text="Đóng",
                   command=dlg.destroy).pack(side=tk.RIGHT, padx=8, pady=6)

    def _show_labels(self):
        messagebox.showinfo("Nhãn dán",
            "Chức năng in nhãn dán sẽ có trong phiên bản tiếp theo.")

    def _add_sample_pieces(self):
        samples = [
            CutPiece(600,  400,  4,  "Compact 1400", True,  "C1",  ""),
            CutPiece(800,  600,  2,  "Compact 1400", True,  "C2",  ""),
            CutPiece(1200, 800,  3,  "Compact 1400", False, "C3",  ""),
            CutPiece(400,  300,  6,  "Compact 1400", True,  "C4",  ""),
            CutPiece(900,  450,  2,  "Compact 1400", True,  "C5",  ""),
            CutPiece(1000, 700,  1,  "Compact 1400", True,  "C6",  ""),
            CutPiece(500,  500,  4,  "Compact 1400", False, "C7",  ""),
            CutPiece(750,  350,  3,  "Compact 1400", True,  "C8",  ""),
        ]
        self.cut_pieces.extend(samples)
        self._refresh_piece_table()
        messagebox.showinfo("Mẫu", f"Đã thêm {len(samples)} mảnh cắt mẫu.")

    def _add_sample_materials(self):
        samples = [
            StockBoard(2440, 1830, 50, "Compact 1400",  price=850000),
            StockBoard(2440, 1220, 30, "MDF 18mm",      price=320000),
            StockBoard(2800, 2070, 20, "Melamine",      price=420000),
        ]
        self.stock_boards.extend(samples)
        self._refresh_stock_table()
        messagebox.showinfo("Mẫu", "Đã thêm 3 loại tấm ván mẫu.")

    def _project_info(self):
        n_types  = len(self.cut_pieces)
        n_pieces = sum(p.quantity for p in self.cut_pieces)
        n_stypes = len(self.stock_boards)
        n_stock  = sum(b.quantity for b in self.stock_boards)
        messagebox.showinfo("Thông tin dự án",
            f"Mảnh cắt: {n_types} loại, {n_pieces} chiếc\n"
            f"Tồn kho : {n_stypes} loại, {n_stock} tấm\n"
            f"Lưỡi cắt: {self.blade_thickness.get()} mm\n"
            f"File     : {self.project_file or '(chưa lưu)'}")

    def _show_help(self):
        dlg = tk.Toplevel(self.root)
        dlg.title("Hướng dẫn sử dụng")
        dlg.geometry("520x400")
        dlg.transient(self.root)
        self._center(dlg, 520, 400)

        txt = tk.Text(dlg, font=('Segoe UI', 9), padx=12, pady=10,
                      wrap=tk.WORD, state=tk.NORMAL)
        txt.pack(fill=tk.BOTH, expand=True)
        guide = """HƯỚNG DẪN SỬ DỤNG PHẦN MỀM CẮT VÁN MDF
═══════════════════════════════════════════

BƯỚC 1: Thêm tấm ván vào TỒN KHO
  • Nhấn "➕ Thêm" trong bảng TỒN KHO (góc dưới trái)
  • Nhập kích thước tấm ván (chiều dài × chiều rộng mm)
  • Nhập số lượng tấm trong kho
  • Nhập tên vật liệu và giá (tùy chọn)
  • Hoặc dùng Menu > Nguyên vật liệu > Thêm vật liệu mẫu

BƯỚC 2: Thêm mảnh cần cắt vào MẢNH CẮT
  • Nhấn "➕ Thêm" trong bảng MẢNH CẮT (góc trên trái)
  • Nhập kích thước mảnh cần cắt (mm)
  • Nhập số lượng mảnh
  • Tích "Cho phép xoay 90°" nếu mảnh không cần định hướng
  • Hoặc dùng Menu > Sản phẩm > Thêm mảnh cắt mẫu
  • Có thể nhập từ file CSV: chiều dài, chiều rộng, số lượng, vật liệu

BƯỚC 3: Chạy tối ưu hóa
  • Nhấn nút ▶ Start (màu xanh lá, góc trên phải)
  • Phần mềm sẽ tính toán cách xếp tối ưu

BƯỚC 4: Xem kết quả
  • Dùng nút ◀ ▶ để chuyển giữa các tấm ván
  • Cuộn chuột để zoom in/out
  • Thanh màu bên dưới hiển thị tỉ lệ sử dụng
  • Bảng thông tin bên phải hiển thị chi tiết từng tấm

BƯỚC 5: Xuất báo cáo
  • Nhấn 🖨 In hoặc Menu > Tập tin > Xuất báo cáo
  • Lưu dự án: Ctrl+S

CÁC PHÍM TẮT:
  Ctrl+N  : Dự án mới
  Ctrl+O  : Mở dự án
  Ctrl+S  : Lưu dự án
  Delete  : Xóa dòng đang chọn trong bảng
  Scroll  : Zoom canvas

ĐỊNH DẠNG FILE CSV NHẬP MẢNH CẮT:
  chiều_dài, chiều_rộng, số_lượng, vật_liệu, nhãn, tên_KH
  Ví dụ:  600,400,4,MDF,cửa,Nguyễn Văn A
"""
        txt.insert(tk.END, guide)
        txt.config(state=tk.DISABLED)
        ttk.Button(dlg, text="Đóng", command=dlg.destroy).pack(pady=6)

    def _about(self):
        messagebox.showinfo("Về phần mềm",
            "Cutting Optimization Pro 2.0\n"
            "Phần mềm Tối ưu hóa Cắt Ván MDF\n\n"
            "Thuật toán: MaxRects – BSSF\n"
            "  + 6 chiến lược sắp xếp tự động\n\n"
            "Tính năng:\n"
            "  ✔ Xếp mảnh tối ưu trên nhiều tấm ván\n"
            "  ✔ Hỗ trợ xoay mảnh 90°\n"
            "  ✔ Hiển thị đồ họa trực quan\n"
            "  ✔ Thống kê tỉ lệ sử dụng & lãng phí\n"
            "  ✔ Nhập/Xuất CSV\n"
            "  ✔ Lưu/Tải dự án JSON\n"
            "  ✔ Cài đặt chiều dày lưỡi cắt\n")

    # ── Utility ────────────────────────────────────────────────────────────────

    def _center(self, win, w, h):
        win.update_idletasks()
        x = self.root.winfo_x() + (self.root.winfo_width()  - w) // 2
        y = self.root.winfo_y() + (self.root.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{x}+{y}")

    def run(self):
        self.root.mainloop()


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    app = MDFCuttingApp()
    app.run()
