"""
analysis.py — move classification with top-3 engine lines
"""
import chess, chess.pgn, math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
from engine import evaluate_board, MinimaxEngine

BOOK_HALFMOVES = 10

LOSS_THRESHOLDS = {"great":20,"excellent":80,"good":200,"inaccuracy":400,"mistake":800}

CLASSIFICATION_SYMBOLS = {
    "brilliant":"!! ✨","great":"!  🌟","excellent":"✓  ","good":"   ",
    "opening":"📖 ","inaccuracy":"?! ⚠","mistake":"?  ❌","blunder":"?? 💥","unknown":"   ",
}
MOVE_GLYPHS = {
    "brilliant":"!!","great":"!","excellent":"✓","good":"",
    "opening":"","inaccuracy":"?!","mistake":"?","blunder":"??","unknown":"",
}
ARROW_COLORS = {
    "brilliant":"#FFD700","great":"#00CC55","excellent":"#44AA44","good":"#AAAAAA",
    "opening":"#5588AA","inaccuracy":"#FFAA00","mistake":"#FF6600","blunder":"#FF2222",
    "unknown":"#777777",
}
EVAL_COLORS = ARROW_COLORS

CLS_BAR_COLOR = {
    "brilliant":"#FFD700","great":"#00CC55","excellent":"#44AA44","good":"#AAAAAA",
    "opening":"#5588AA","inaccuracy":"#FFAA44","mistake":"#FF8800","blunder":"#FF2222",
}


@dataclass
class TopMove:
    uci:  str
    san:  str
    eval_cp: float   # white-relative cp after this move
    delta_cp: float  # from mover's perspective vs current position


@dataclass
class MoveAnalysis:
    move_number:     int
    color:           str
    move_san:        str
    move_uci:        str
    eval_before:     float
    eval_after:      float
    best_eval_after: float
    cp_loss:         float
    classification:  str
    best_move_uci:   Optional[str] = None
    comment:         str = ""
    top_moves:       List[TopMove] = field(default_factory=list)


@dataclass
class GameAnalysis:
    moves: List[MoveAnalysis] = field(default_factory=list)
    white_accuracy: float = 0.0;  black_accuracy: float = 0.0
    white_brilliant:int=0; white_great:int=0; white_excellent:int=0
    white_good:int=0; white_inaccuracies:int=0
    white_mistakes:int=0; white_blunders:int=0
    black_brilliant:int=0; black_great:int=0; black_excellent:int=0
    black_good:int=0; black_inaccuracies:int=0
    black_mistakes:int=0; black_blunders:int=0


_ENGINE = MinimaxEngine(depth=1)


def _static(board: chess.Board) -> float:
    if board.is_checkmate(): return -9999 if board.turn==chess.WHITE else 9999
    if board.is_game_over(): return 0.0
    return float(evaluate_board(board))


def _top3(board: chess.Board, stockfish=None) -> List[TopMove]:
    """Return top 3 engine moves with evals (fast: static eval after move)."""
    color = board.turn
    results = []

    if stockfish and stockfish.engine:
        try:
            infos = stockfish.engine.analyse(
                board, chess.engine.Limit(time=0.08), multipv=3)
            if not isinstance(infos, list): infos = [infos]
            for info in infos[:3]:
                pv = info.get("pv",[])
                if not pv: continue
                sc = info.get("score")
                if not sc: continue
                s = sc.white()
                val = (9999 if s.mate()>0 else -9999) if s.is_mate() else float(s.score())
                b2 = board.copy(); b2.push(pv[0])
                try: san = board.san(pv[0])
                except: san = pv[0].uci()
                delta = (val - _static(board))
                delta = delta if color==chess.WHITE else -delta
                results.append(TopMove(uci=pv[0].uci(),san=san,eval_cp=val,delta_cp=delta))
            if results: return results
        except Exception:
            pass

    # Fallback: evaluate all legal moves statically, take top 3
    scored = []
    for mv in board.legal_moves:
        b2 = board.copy(); b2.push(mv)
        ev = _static(b2)
        scored.append((mv, ev))
    scored.sort(key=lambda x: x[1] if color==chess.WHITE else -x[1], reverse=True)
    eb = _static(board)
    for mv, ev in scored[:3]:
        try: san = board.san(mv)
        except: san = mv.uci()
        delta = (ev-eb) if color==chess.WHITE else (eb-ev)
        results.append(TopMove(uci=mv.uci(),san=san,eval_cp=ev,delta_cp=delta))
    return results


def _best_and_eval(board, stockfish=None):
    tops = _top3(board, stockfish)
    if tops: return tops[0].uci, tops[0].eval_cp
    return None, _static(board)


def _classify(cp_loss, half_idx):
    if half_idx < BOOK_HALFMOVES and cp_loss < 120: return "opening"
    if cp_loss < LOSS_THRESHOLDS["great"]:          return "great"
    if cp_loss < LOSS_THRESHOLDS["excellent"]:      return "excellent"
    if cp_loss < LOSS_THRESHOLDS["good"]:           return "good"
    if cp_loss < LOSS_THRESHOLDS["inaccuracy"]:     return "inaccuracy"
    if cp_loss < LOSS_THRESHOLDS["mistake"]:        return "mistake"
    return "blunder"


def analyze_game(board_history, moves, move_sans, stockfish=None, on_progress=None):
    analysis = GameAnalysis()
    prev_eval = None
    for i, move in enumerate(moves):
        if on_progress: on_progress(i+1, len(moves))
        board = board_history[i].copy()
        color = board.turn
        eb = prev_eval if prev_eval is not None else _static(board)
        tops = _top3(board, stockfish)
        best_uci = tops[0].uci if tops else None
        best_ea  = tops[0].eval_cp if tops else eb
        b2 = board.copy(); b2.push(move)
        ea = _static(b2); prev_eval = ea
        cp_loss = max(0.0, (best_ea-ea) if color==chess.WHITE else (ea-best_ea))
        cls = _classify(cp_loss, i)
        col_str = "White" if color==chess.WHITE else "Black"
        # eval display: show mate as #
        if abs(ea) >= 9000:
            comment = "#" if ea>0 else "-#"
        else:
            comment = f"{ea/100:+.2f}"
        analysis.moves.append(MoveAnalysis(
            move_number=i//2+1, color=col_str,
            move_san=move_sans[i] if i<len(move_sans) else move.uci(),
            move_uci=move.uci(), eval_before=eb, eval_after=ea,
            best_eval_after=best_ea, cp_loss=cp_loss, classification=cls,
            best_move_uci=best_uci, comment=comment, top_moves=tops,
        ))
        attr = col_str.lower()
        if   cls=="brilliant":  setattr(analysis, f"{attr}_brilliant",  getattr(analysis,f"{attr}_brilliant")+1)
        elif cls=="great":      setattr(analysis, f"{attr}_great",      getattr(analysis,f"{attr}_great")+1)
        elif cls=="excellent":  setattr(analysis, f"{attr}_excellent",  getattr(analysis,f"{attr}_excellent")+1)
        elif cls=="good":       setattr(analysis, f"{attr}_good",       getattr(analysis,f"{attr}_good")+1)
        elif cls=="inaccuracy": setattr(analysis, f"{attr}_inaccuracies",getattr(analysis,f"{attr}_inaccuracies")+1)
        elif cls=="mistake":    setattr(analysis, f"{attr}_mistakes",   getattr(analysis,f"{attr}_mistakes")+1)
        elif cls=="blunder":    setattr(analysis, f"{attr}_blunders",   getattr(analysis,f"{attr}_blunders")+1)

    def accuracy(ms):
        if not ms: return 100.0
        avg = sum(m.cp_loss for m in ms)/len(ms)
        return max(0.0,min(100.0, 103.1668*math.exp(-0.04354*avg**0.5869)))
    wm=[m for m in analysis.moves if m.color=="White"]
    bm=[m for m in analysis.moves if m.color=="Black"]
    analysis.white_accuracy=accuracy(wm); analysis.black_accuracy=accuracy(bm)
    return analysis


def print_analysis(a):
    print("\n"+"="*68)
    for m in a.moves:
        g=MOVE_GLYPHS.get(m.classification,"")
        print(f"  {m.move_number:>3}({m.color[:1]}) {m.move_san:<8} {m.classification:<12} "
              f"{g:<3} eval {m.comment}  loss {m.cp_loss/100:.2f}p")
    print("-"*68)
    print(f"  {'':14} {'WHITE':^16} {'BLACK':^16}")
    for label,wa,ba in [
        ("Accuracy",f"{a.white_accuracy:.1f}%",f"{a.black_accuracy:.1f}%"),
        ("Brilliant",str(a.white_brilliant),str(a.black_brilliant)),
        ("Great",str(a.white_great),str(a.black_great)),
        ("Excellent",str(a.white_excellent),str(a.black_excellent)),
        ("Good",str(a.white_good),str(a.black_good)),
        ("Inaccuracy",str(a.white_inaccuracies),str(a.black_inaccuracies)),
        ("Mistake",str(a.white_mistakes),str(a.black_mistakes)),
        ("Blunder",str(a.white_blunders),str(a.black_blunders)),
    ]:
        print(f"  {label:<14} {wa:^16} {ba:^16}")
    print("="*68+"\n")


def save_pgn(board, moves, move_sans, position_id, analysis=None, filename="chess960_game.pgn"):
    import datetime
    game=chess.pgn.Game()
    game.headers.update({"Event":"Chess960","Site":"Chess960 Engine",
        "Date":datetime.date.today().strftime("%Y.%m.%d"),
        "White":"Human","Black":"AI Engine","Variant":"Chess960",
        "SetUp":"1","Chess960Position":str(position_id)})
    if board.is_checkmate():
        game.headers["Result"]="0-1" if board.turn==chess.WHITE else "1-0"
    elif board.is_game_over(): game.headers["Result"]="1/2-1/2"
    else: game.headers["Result"]="*"
    tmp=chess.Board.from_chess960_pos(position_id); tmp.chess960=True
    game.headers["FEN"]=tmp.fen()
    node=game
    for i,move in enumerate(moves):
        node=node.add_variation(move)
        if analysis and i<len(analysis.moves):
            ma=analysis.moves[i]
            g=MOVE_GLYPHS.get(ma.classification,"")
            node.comment=f"{ma.classification} {g} eval={ma.comment}"
        tmp.push(move)
    try:
        with open(filename,"w",encoding="utf-8") as f: print(game,file=f)
        return filename
    except IOError: return ""