"""
engine.py
Chess960 AI Engine: Minimax with Alpha-Beta Pruning + optional Stockfish integration.
"""

import chess
import chess.engine
import random
import os
import sys
from typing import Optional, Tuple

# ─── Piece Values ────────────────────────────────────────────────────────────
PIECE_VALUES = {
    chess.PAWN:   100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK:   500,
    chess.QUEEN:  900,
    chess.KING:   20000,
}

# Piece-Square Tables (index 0 = a1, index 63 = h8, White perspective)
PST = {
    chess.PAWN: [
         0,  0,  0,  0,  0,  0,  0,  0,
        50, 50, 50, 50, 50, 50, 50, 50,
        10, 10, 20, 30, 30, 20, 10, 10,
         5,  5, 10, 25, 25, 10,  5,  5,
         0,  0,  0, 20, 20,  0,  0,  0,
         5, -5,-10,  0,  0,-10, -5,  5,
         5, 10, 10,-20,-20, 10, 10,  5,
         0,  0,  0,  0,  0,  0,  0,  0,
    ],
    chess.KNIGHT: [
        -50,-40,-30,-30,-30,-30,-40,-50,
        -40,-20,  0,  0,  0,  0,-20,-40,
        -30,  0, 10, 15, 15, 10,  0,-30,
        -30,  5, 15, 20, 20, 15,  5,-30,
        -30,  0, 15, 20, 20, 15,  0,-30,
        -30,  5, 10, 15, 15, 10,  5,-30,
        -40,-20,  0,  5,  5,  0,-20,-40,
        -50,-40,-30,-30,-30,-30,-40,-50,
    ],
    chess.BISHOP: [
        -20,-10,-10,-10,-10,-10,-10,-20,
        -10,  0,  0,  0,  0,  0,  0,-10,
        -10,  0,  5, 10, 10,  5,  0,-10,
        -10,  5,  5, 10, 10,  5,  5,-10,
        -10,  0, 10, 10, 10, 10,  0,-10,
        -10, 10, 10, 10, 10, 10, 10,-10,
        -10,  5,  0,  0,  0,  0,  5,-10,
        -20,-10,-10,-10,-10,-10,-10,-20,
    ],
    chess.ROOK: [
         0,  0,  0,  0,  0,  0,  0,  0,
         5, 10, 10, 10, 10, 10, 10,  5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
         0,  0,  0,  5,  5,  0,  0,  0,
    ],
    chess.QUEEN: [
        -20,-10,-10, -5, -5,-10,-10,-20,
        -10,  0,  0,  0,  0,  0,  0,-10,
        -10,  0,  5,  5,  5,  5,  0,-10,
         -5,  0,  5,  5,  5,  5,  0, -5,
          0,  0,  5,  5,  5,  5,  0, -5,
        -10,  5,  5,  5,  5,  5,  0,-10,
        -10,  0,  5,  0,  0,  0,  0,-10,
        -20,-10,-10, -5, -5,-10,-10,-20,
    ],
    chess.KING: [
        -30,-40,-40,-50,-50,-40,-40,-30,
        -30,-40,-40,-50,-50,-40,-40,-30,
        -30,-40,-40,-50,-50,-40,-40,-30,
        -30,-40,-40,-50,-50,-40,-40,-30,
        -20,-30,-30,-40,-40,-30,-30,-20,
        -10,-20,-20,-20,-20,-20,-20,-10,
         20, 20,  0,  0,  0,  0, 20, 20,
         20, 30, 10,  0,  0, 10, 30, 20,
    ],
}


# ─── Chess960 Position Generator ────────────────────────────────────────────
def generate_chess960_fen(position_id: Optional[int] = None) -> Tuple[str, int]:
    """
    Generate a valid Chess960 starting FEN using python-chess built-in support.
    Returns (fen_string, position_id).
    """
    if position_id is None:
        position_id = random.randint(0, 959)
    position_id = position_id % 960

    board = chess.Board.from_chess960_pos(position_id)
    return board.fen(), position_id


def new_chess960_board(position_id: Optional[int] = None) -> Tuple[chess.Board, int]:
    """Create a new Chess960 board. Returns (board, position_id)."""
    if position_id is None:
        position_id = random.randint(0, 959)
    position_id = position_id % 960

    board = chess.Board.from_chess960_pos(position_id)
    board.chess960 = True
    return board, position_id


# ─── Static Evaluation ───────────────────────────────────────────────────────
def evaluate_board(board: chess.Board) -> float:
    """
    Static evaluation of a board position.
    Positive = White advantage, Negative = Black advantage.
    Returns score in centipawns.
    """
    if board.is_checkmate():
        return -99999 if board.turn == chess.WHITE else 99999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0

    score = 0
    for sq in chess.SQUARES:
        piece = board.piece_at(sq)
        if piece is None:
            continue
        val = PIECE_VALUES.get(piece.piece_type, 0)
        # PST: white uses sq index directly, black mirrors vertically
        pst_table = PST.get(piece.piece_type, [0] * 64)
        if piece.color == chess.WHITE:
            pst_sq = sq  # a1=0 .. h8=63, but PST is rank 0 at bottom
            # Flip: PST row 0 = rank 8 (top), so mirror
            r, f = divmod(sq, 8)
            pst_idx = (7 - r) * 8 + f
            pst_val = pst_table[pst_idx]
            score += val + pst_val
        else:
            r, f = divmod(sq, 8)
            pst_idx = r * 8 + f
            pst_val = pst_table[pst_idx]
            score -= val + pst_val

    return score


# ─── Move Ordering ───────────────────────────────────────────────────────────
def order_moves(board: chess.Board):
    """Order moves: captures first (MVV-LVA), then checks, then quiet moves."""
    def move_score(move):
        score = 0
        if board.is_capture(move):
            victim = board.piece_at(move.to_square)
            attacker = board.piece_at(move.from_square)
            if victim and attacker:
                score += 10 * PIECE_VALUES.get(victim.piece_type, 0) - PIECE_VALUES.get(attacker.piece_type, 0)
            else:
                score += 500
        if move.promotion:
            score += PIECE_VALUES.get(move.promotion, 0)
        if board.gives_check(move):
            score += 50
        return score

    return sorted(board.legal_moves, key=move_score, reverse=True)


# ─── Minimax with Alpha-Beta Pruning ─────────────────────────────────────────
class MinimaxEngine:
    def __init__(self, depth: int = 3):
        self.depth = depth
        self.nodes_searched = 0

    def get_best_move(self, board: chess.Board) -> Optional[chess.Move]:
        """Return the best move for the current position."""
        self.nodes_searched = 0
        legal = list(board.legal_moves)
        if not legal:
            return None

        best_move = None
        is_white = board.turn == chess.WHITE
        best_score = -float('inf') if is_white else float('inf')
        alpha, beta = -float('inf'), float('inf')

        for move in order_moves(board):
            board.push(move)
            score = self._minimax(board, self.depth - 1, alpha, beta, not is_white)
            board.pop()

            if is_white and score > best_score:
                best_score = score
                best_move = move
                alpha = max(alpha, score)
            elif not is_white and score < best_score:
                best_score = score
                best_move = move
                beta = min(beta, score)

        return best_move

    def _minimax(self, board: chess.Board, depth: int, alpha: float, beta: float, maximizing: bool) -> float:
        self.nodes_searched += 1

        if board.is_game_over():
            if board.is_checkmate():
                return -99999 + (self.depth - depth) if maximizing else 99999 - (self.depth - depth)
            return 0  # draw

        if depth == 0:
            return evaluate_board(board)

        if maximizing:
            max_eval = -float('inf')
            for move in order_moves(board):
                board.push(move)
                val = self._minimax(board, depth - 1, alpha, beta, False)
                board.pop()
                max_eval = max(max_eval, val)
                alpha = max(alpha, val)
                if beta <= alpha:
                    break
            return max_eval
        else:
            min_eval = float('inf')
            for move in order_moves(board):
                board.push(move)
                val = self._minimax(board, depth - 1, alpha, beta, True)
                board.pop()
                min_eval = min(min_eval, val)
                beta = min(beta, val)
                if beta <= alpha:
                    break
            return min_eval


# ─── Stockfish Engine Wrapper ─────────────────────────────────────────────────
class StockfishEngine:
    """Wrapper around python-chess Stockfish integration.
    Auto-downloads Stockfish if not found locally.
    """

    STOCKFISH_PATHS = [
        "stockfish",
        "/usr/games/stockfish",
        "/usr/local/bin/stockfish",
        r"C:\Program Files\Stockfish\stockfish.exe",
        r"C:\stockfish\stockfish.exe",
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "stockfish"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "stockfish.exe"),
    ]

    # Stockfish 17 lite builds (~5 MB) hosted on GitHub releases
    DOWNLOAD_URLS = {
        "win64": "https://github.com/official-stockfish/Stockfish/releases/download/sf_17/stockfish-windows-x86-64.zip",
        "linux": "https://github.com/official-stockfish/Stockfish/releases/download/sf_17/stockfish-ubuntu-x86-64.tar",
        "darwin": "https://github.com/official-stockfish/Stockfish/releases/download/sf_17/stockfish-macos-x86-64.tar",
    }

    def __init__(self, depth: int = 10, time_limit: float = 1.0):
        self.depth = depth
        self.time_limit = time_limit
        self.engine = None
        self._path = None

    def start(self) -> bool:
        """Try to start Stockfish. Auto-downloads if not found. Returns True if successful."""
        # 1. Try existing paths first
        for path in self.STOCKFISH_PATHS:
            try:
                self.engine = chess.engine.SimpleEngine.popen_uci(path)
                self._path = path
                print(f"[Stockfish] Loaded from: {path}")
                return True
            except (FileNotFoundError, chess.engine.EngineError, OSError):
                continue

        # 2. Try to auto-download
        print("[Stockfish] Not found locally. Attempting auto-download...")
        downloaded_path = self._auto_download()
        if downloaded_path:
            try:
                self.engine = chess.engine.SimpleEngine.popen_uci(downloaded_path)
                self._path = downloaded_path
                print(f"[Stockfish] Auto-download successful: {downloaded_path}")
                return True
            except Exception as e:
                print(f"[Stockfish] Download succeeded but failed to start: {e}")

        print("[Stockfish] Unavailable. Using built-in Minimax engine.")
        return False

    def _auto_download(self) -> Optional[str]:
        """Download Stockfish binary for the current platform. Returns path or None."""
        import platform, urllib.request, zipfile, tarfile, stat, tempfile

        system = platform.system().lower()
        dest_dir = os.path.dirname(os.path.abspath(__file__))

        if system == "windows":
            url = self.DOWNLOAD_URLS["win64"]
            exe_name = "stockfish.exe"
        elif system == "linux":
            url = self.DOWNLOAD_URLS["linux"]
            exe_name = "stockfish"
        elif system == "darwin":
            url = self.DOWNLOAD_URLS["darwin"]
            exe_name = "stockfish"
        else:
            print(f"[Stockfish] Unsupported platform: {system}")
            return None

        dest_path = os.path.join(dest_dir, exe_name)
        tmp_file  = os.path.join(tempfile.gettempdir(), "stockfish_download")

        try:
            print(f"[Stockfish] Downloading from {url} ...")
            urllib.request.urlretrieve(url, tmp_file)
            print("[Stockfish] Download complete. Extracting...")

            if url.endswith(".zip"):
                with zipfile.ZipFile(tmp_file, "r") as z:
                    for member in z.namelist():
                        if member.endswith(exe_name) or member.endswith("stockfish"):
                            with z.open(member) as src, open(dest_path, "wb") as dst:
                                dst.write(src.read())
                            break
            else:
                with tarfile.open(tmp_file) as t:
                    for member in t.getmembers():
                        if member.name.endswith("stockfish"):
                            f = t.extractfile(member)
                            if f:
                                with open(dest_path, "wb") as dst:
                                    dst.write(f.read())
                            break

            # Make executable on Unix
            if system != "windows":
                os.chmod(dest_path, os.stat(dest_path).st_mode | stat.S_IEXEC)

            os.remove(tmp_file)
            return dest_path if os.path.exists(dest_path) else None

        except Exception as e:
            print(f"[Stockfish] Auto-download failed: {e}")
            try: os.remove(tmp_file)
            except Exception: pass
            return None

    def get_best_move(self, board: chess.Board) -> Optional[chess.Move]:
        if self.engine is None:
            return None
        try:
            result = self.engine.play(
                board,
                chess.engine.Limit(depth=self.depth, time=self.time_limit),
                ponder=False
            )
            return result.move
        except Exception as e:
            print(f"[Stockfish] Error getting move: {e}")
            return None

    def evaluate(self, board: chess.Board, time_limit: float = 0.1) -> Optional[float]:
        """Return centipawn score (white-relative) or None."""
        if self.engine is None:
            return None
        try:
            info = self.engine.analyse(board, chess.engine.Limit(time=time_limit))
            score = info["score"].white()
            if score.is_mate():
                mate_in = score.mate()
                return 10000 if mate_in > 0 else -10000
            return float(score.score())
        except Exception:
            return None

    def quit(self):
        if self.engine:
            try:
                self.engine.quit()
            except Exception:
                pass
            self.engine = None


# ─── Unified AI Player ────────────────────────────────────────────────────────
class AIPlayer:
    """
    Unified AI: tries Stockfish first, falls back to Minimax.
    """
    def __init__(self, depth: int = 3, stockfish_depth: int = 10, use_stockfish: bool = True):
        self.minimax = MinimaxEngine(depth=depth)
        self.stockfish = StockfishEngine(depth=stockfish_depth) if use_stockfish else None
        self.using_stockfish = False

        if use_stockfish and self.stockfish:
            self.using_stockfish = self.stockfish.start()

    def get_best_move(self, board: chess.Board) -> Optional[chess.Move]:
        if self.using_stockfish:
            move = self.stockfish.get_best_move(board)
            if move:
                return move
        return self.minimax.get_best_move(board)

    def get_engine_name(self) -> str:
        return "Stockfish" if self.using_stockfish else f"Minimax (depth {self.minimax.depth})"

    def quit(self):
        if self.stockfish and self.using_stockfish:
            self.stockfish.quit()