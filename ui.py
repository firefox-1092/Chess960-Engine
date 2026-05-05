"""
ui.py — Chess960 GUI with full chess.com-style analysis
"""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import chess, threading, queue, math
from typing import Optional, List

from engine import AIPlayer, new_chess960_board
from analysis import (analyze_game, print_analysis, save_pgn, GameAnalysis,
                      CLASSIFICATION_SYMBOLS, MOVE_GLYPHS, ARROW_COLORS,
                      EVAL_COLORS, CLS_BAR_COLOR)

# Palette — modern flat dark
C_LIGHT="#F0D9B5"; C_DARK="#B58863"
C_SEL_L="#F6F669"; C_SEL_D="#C8CA30"
C_LAST_L="#CDD26A"; C_LAST_D="#AABA42"
C_CHECK="#E83030"; SURROUND="#1A0F00"
BG="#0D1117"; PANEL_BG="#161B22"; CARD_BG="#21262D"
ACCENT="#F78166"; GOLD="#E3B341"; TEXT="#E6EDF3"; MUTED="#8B949E"; BORDER="#30363D"
GRAPH_H = 100   # height of eval graph in px

# Modern font stack (Segoe UI on Windows, falls back gracefully)
import tkinter.font as tkfont
_FF = "Segoe UI"   # will be validated after root exists

UNI={(chess.PAWN,chess.WHITE):"♙",(chess.KNIGHT,chess.WHITE):"♘",
     (chess.BISHOP,chess.WHITE):"♗",(chess.ROOK,chess.WHITE):"♖",
     (chess.QUEEN,chess.WHITE):"♕",(chess.KING,chess.WHITE):"♔",
     (chess.PAWN,chess.BLACK):"♟",(chess.KNIGHT,chess.BLACK):"♞",
     (chess.BISHOP,chess.BLACK):"♝",(chess.ROOK,chess.BLACK):"♜",
     (chess.QUEEN,chess.BLACK):"♛",(chess.KING,chess.BLACK):"♚"}

CLS_TAG={"blunder":"blunder","mistake":"mistake","inaccuracy":"inaccuracy",
         "great":"great","excellent":"great","brilliant":"great","opening":"opening"}
CLS_GLYPH_COLOR={"blunder":"#FF3333","mistake":"#FF7700","inaccuracy":"#FFAA33",
                  "great":"#44FF88","excellent":"#44CC66","brilliant":"#FFD700",
                  "opening":"#88AACC","good":"#AAAAAA","unknown":"#666666"}



def _lighten(hex_color, factor=0.15):
    """Lighten a hex color by factor."""
    try:
        h=hex_color.lstrip("#")
        r,g,b=int(h[0:2],16),int(h[2:4],16),int(h[4:6],16)
        r=min(255,int(r+(255-r)*factor))
        g=min(255,int(g+(255-g)*factor))
        b=min(255,int(b+(255-b)*factor))
        return f"#{r:02x}{g:02x}{b:02x}"
    except Exception:
        return hex_color


class Chess960App:
    def __init__(self, root):
        self.root=root
        self.root.title("Chess960  —  Fischer Random Chess Engine")
        self.root.configure(bg=BG); self.root.minsize(720,580)
        try:    self.root.state("zoomed")
        except Exception:
            try: self.root.attributes("-zoomed",True)
            except: self.root.geometry("1280x820")

        # game state
        self.board:Optional[chess.Board]=None
        self.position_id=0
        self.board_history:List[chess.Board]=[]
        self.move_list:List[chess.Move]=[]
        self.move_sans:List[str]=[]
        self.selected_sq:Optional[int]=None
        self.legal_targets:List[int]=[]
        self.last_move:Optional[chess.Move]=None
        self.human_color=chess.WHITE
        self.game_over=False; self.ai_thinking=False; self.flipped=False

        # analysis
        self.analysis_result:Optional[GameAnalysis]=None
        self._cache_len=-1
        self.review_mode=False; self.review_index=0

        # drag
        self.drag_from=None; self.drag_x=self.drag_y=0

        # settings
        self.player_color_var=tk.StringVar(value="White")
        self.ai_depth_var=tk.IntVar(value=3)

        self.ai_player:Optional[AIPlayer]=None
        self.ai_queue=queue.Queue()
        self.panel_visible=True

        self._build_ui()
        # Validate font
        global _FF
        try:
            tkfont.Font(family=_FF, size=10)
        except Exception:
            _FF = "Arial"
        self.root.bind("<Configure>", lambda e: self._on_resize())
        self.root.bind("<Left>",  lambda e: self._review_prev() if self.review_mode else None)
        self.root.bind("<Right>", lambda e: self._review_next() if self.review_mode else None)
        self.root.bind("<Home>",  lambda e: self._review_start() if self.review_mode else None)
        self.root.bind("<End>",   lambda e: self._review_end()   if self.review_mode else None)
        self._new_game()

    # =========================================================================
    #  UI BUILD
    # =========================================================================
    def _build_ui(self):
        self.root.columnconfigure(0,weight=0)   # toggle strip
        self.root.columnconfigure(1,weight=1)   # board
        self.root.columnconfigure(2,minsize=300,weight=0)  # panel
        self.root.rowconfigure(0,weight=1)

        # Toggle strip
        ts=tk.Frame(self.root,bg="#111122",width=22)
        ts.grid(row=0,column=0,sticky="ns"); ts.grid_propagate(False)
        self.toggle_btn=tk.Button(ts,text="◀",command=self._toggle_panel,
            font=(_FF,11,"bold"),bg="#111122",fg=GOLD,
            relief=tk.FLAT,bd=0,cursor="hand2",width=2)
        self.toggle_btn.pack(expand=True)

        # Board container
        left=tk.Frame(self.root,bg=BG)
        left.grid(row=0,column=1,sticky="nsew",padx=(8,6),pady=12)
        left.rowconfigure(1,weight=1); left.columnconfigure(0,weight=1)

        hdr=tk.Frame(left,bg=BG); hdr.grid(row=0,column=0,sticky="ew",pady=(0,8))
        tk.Label(hdr,text="♟",font=("Segoe UI Symbol",20),fg=GOLD,bg=BG).pack(side=tk.LEFT,padx=(0,8))
        tk.Label(hdr,text="CHESS 960",font=(_FF,16,"bold"),fg=TEXT,bg=BG).pack(side=tk.LEFT)
        tk.Label(hdr,text=" · FISCHER RANDOM",font=(_FF,11),fg=MUTED,bg=BG).pack(side=tk.LEFT,pady=(4,0))

        self.canvas=tk.Canvas(left,bg=SURROUND,highlightthickness=0,cursor="hand2")
        self.canvas.grid(row=1,column=0,sticky="nsew")

        # Eval graph (always shown)
        self.graph_frame=tk.Frame(left,bg=BG,height=GRAPH_H+20)
        self.graph_frame.grid(row=2,column=0,sticky="ew",pady=(6,0))
        self.graph_frame.grid_propagate(False)
        self.graph_canvas=tk.Canvas(self.graph_frame,bg="#111122",
                                     height=GRAPH_H,highlightthickness=0)
        self.graph_canvas.pack(fill=tk.X,expand=True,padx=2)
        self.graph_lbl=tk.Label(self.graph_frame,text="Evaluation graph  (step through review to see position)",
                                 font=(_FF,8),fg=MUTED,bg=BG)
        self.graph_lbl.pack()

        # Review nav bar
        self.review_bar=tk.Frame(left,bg=BG)
        self.review_bar.grid(row=3,column=0,sticky="ew",pady=(4,0))
        self.review_bar.grid_remove()   # hidden until analysis starts
        self._build_review_bar()

        self.pos_label=tk.Label(left,text="",font=(_FF,9),fg=MUTED,bg=BG,pady=2)
        self.pos_label.grid(row=4,column=0,sticky="w",pady=(2,0))

        self.canvas.bind("<Button-1>",self._on_press)
        self.canvas.bind("<B1-Motion>",self._on_drag)
        self.canvas.bind("<ButtonRelease-1>",self._on_release)

        # ── Right panel (game mode + analysis mode) ────────────────────────────
        self.panel=tk.Frame(self.root,bg=PANEL_BG,width=300)
        self.panel.grid(row=0,column=2,sticky="nsew")
        self.panel.grid_propagate(False)
        self.panel.columnconfigure(0,weight=1)

        # ── GAME panel (shown during play) ────────────────────────────────────
        self.game_panel=tk.Frame(self.panel,bg=PANEL_BG)
        self.game_panel.pack(fill=tk.BOTH,expand=True)
        self.game_panel.columnconfigure(0,weight=1)
        r=0

        sb=tk.Frame(self.game_panel,bg=CARD_BG)
        sb.grid(row=r,column=0,sticky="ew",padx=10,pady=(14,4)); r+=1
        self.status_var=tk.StringVar(value="Loading…")
        tk.Label(sb,textvariable=self.status_var,font=(_FF,12,"bold"),
                 fg=TEXT,bg=CARD_BG,wraplength=255,justify=tk.CENTER,pady=12
                 ).pack(fill=tk.X,padx=6)

        self.think_var=tk.StringVar(value="")
        tk.Label(self.game_panel,textvariable=self.think_var,font=(_FF,9),
                 fg=ACCENT,bg=PANEL_BG).grid(row=r,column=0,pady=(0,2)); r+=1

        self._sh(self.game_panel,"SETTINGS",r)
        sf=self._card(self.game_panel,r); r+=1
        tk.Label(sf,text="Play as",font=(_FF,8),fg=MUTED,bg=PANEL_BG
                 ).pack(anchor="w",padx=8,pady=(6,2))
        ttk.Combobox(sf,textvariable=self.player_color_var,
                     values=["White","Black","Random"],state="readonly",width=13
                     ).pack(anchor="w",padx=8,pady=(0,4))
        tk.Label(sf,text="AI Depth  (1=fast · 5=strong)",font=(_FF,8),
                 fg=MUTED,bg=PANEL_BG).pack(anchor="w",padx=8)
        tk.Scale(sf,variable=self.ai_depth_var,from_=1,to=5,orient=tk.HORIZONTAL,
                 length=250,bg=PANEL_BG,fg=TEXT,troughcolor=CARD_BG,
                 highlightthickness=0,activebackground=ACCENT,showvalue=True,
                 font=(_FF,9)).pack(anchor="w",padx=8,pady=(0,8))

        self._sh(self.game_panel,"ACTIONS",r)
        bf=self._card(self.game_panel,r); r+=1
        self._btn(bf,"⟳   New Chess960 Game", self._new_game,      ACCENT)
        self._btn(bf,"↩   Undo Move",          self._undo_move,     "#334466")
        self._btn(bf,"⊞   Flip Board",         self._flip_board,    "#334466")
        self._btn(bf,"🏳   Resign",             self._resign,        "#662222")
        self._btn(bf,"📊  Analyse Game",        self._start_analysis,"#224488")
        self._btn(bf,"💾  Save PGN",            self._save_pgn,      "#224433")

        self._sh(self.game_panel,"CAPTURED",r)
        cf=self._card(self.game_panel,r); r+=1
        tk.Label(cf,text="▲ White took:",font=(_FF,8),fg=MUTED,bg=PANEL_BG
                 ).pack(anchor="w",padx=8)
        self.cap_w=tk.StringVar(value="—")
        tk.Label(cf,textvariable=self.cap_w,font=(_FF,14),fg=TEXT,bg=PANEL_BG
                 ).pack(anchor="w",padx=8,pady=(0,2))
        tk.Label(cf,text="▼ Black took:",font=(_FF,8),fg=MUTED,bg=PANEL_BG
                 ).pack(anchor="w",padx=8)
        self.cap_b=tk.StringVar(value="—")
        tk.Label(cf,textvariable=self.cap_b,font=(_FF,14),fg=TEXT,bg=PANEL_BG
                 ).pack(anchor="w",padx=8,pady=(0,4))

        self._sh(self.game_panel,"MOVE HISTORY",r)
        hf=self._card(self.game_panel,r); r+=1
        self.game_panel.rowconfigure(r-1,weight=1)
        sb2=tk.Scrollbar(hf,bg=PANEL_BG); sb2.pack(side=tk.RIGHT,fill=tk.Y)
        self.hist=tk.Text(hf,width=28,height=10,font=(_FF,10),
                           bg="#0D0D1E",fg="#CCCCCC",yscrollcommand=sb2.set,
                           relief=tk.FLAT,state=tk.DISABLED,wrap=tk.WORD,padx=4,pady=4)
        self.hist.pack(fill=tk.BOTH,expand=True); sb2.config(command=self.hist.yview)
        for tag,col,bold in [
            ("num",MUTED,False),("wmove","#FFFFFF",True),("bmove","#AAAAEE",False),
            ("blunder","#FF4444",True),("mistake","#FF8844",False),
            ("great","#66FF88",False),("inaccuracy","#FFAA44",False),("opening","#88AABB",False),
        ]:
            kw={"foreground":col}
            if bold: kw["font"]=("Courier",10,"bold")
            self.hist.tag_config(tag,**kw)

        self.eng_var=tk.StringVar(value="Engine: initialising…")
        tk.Label(self.game_panel,textvariable=self.eng_var,font=(_FF,8),
                 fg="#444466",bg=PANEL_BG
                 ).grid(row=r,column=0,sticky="sw",padx=10,pady=(4,8))

        # ── ANALYSIS panel (shown during review) ──────────────────────────────
        self.analysis_panel=tk.Frame(self.panel,bg=PANEL_BG)
        self.analysis_panel.columnconfigure(0,weight=1)

        # Analysis header
        ah=tk.Frame(self.analysis_panel,bg=CARD_BG)
        ah.pack(fill=tk.X,padx=10,pady=(12,4))
        tk.Label(ah,text="📊  GAME ANALYSIS",font=(_FF,11,"bold"),
                 fg=GOLD,bg=CARD_BG,pady=8).pack(fill=tk.X,padx=8)

        # Current move info box
        self.cur_move_frame=tk.Frame(self.analysis_panel,bg="#0A1828",
                                      highlightthickness=1,highlightbackground=BORDER)
        self.cur_move_frame.pack(fill=tk.X,padx=10,pady=(4,2))
        self.cur_move_var=tk.StringVar(value="")
        tk.Label(self.cur_move_frame,textvariable=self.cur_move_var,
                 font=(_FF,10,"bold"),fg=TEXT,bg="#0A1828",
                 wraplength=260,justify=tk.LEFT,padx=8,pady=6
                 ).pack(fill=tk.X)

        # Eval bar (horizontal)
        ebf=tk.Frame(self.analysis_panel,bg=BG)
        ebf.pack(fill=tk.X,padx=10,pady=(2,4))
        self.eval_bar_canvas=tk.Canvas(ebf,height=18,bg="#222233",highlightthickness=0)
        self.eval_bar_canvas.pack(fill=tk.X)
        self.eval_bar_lbl=tk.Label(ebf,text="",font=(_FF,9),fg=MUTED,bg=BG)
        self.eval_bar_lbl.pack(anchor="w")

        # Engine lines (top 3)
        self._sh_inline(self.analysis_panel,"ENGINE LINES  (top 3 continuations)")
        lines_f=tk.Frame(self.analysis_panel,bg="#0A1828",
                          highlightthickness=1,highlightbackground=BORDER)
        lines_f.pack(fill=tk.X,padx=10,pady=(18,4))
        self.line_vars=[tk.StringVar(value="") for _ in range(3)]
        self.line_lbls=[]
        for i,v in enumerate(self.line_vars):
            prefix_colors=["#FFD700","#AAAAAA","#666666"]
            f=tk.Frame(lines_f,bg="#0A1828"); f.pack(fill=tk.X,pady=1)
            tk.Label(f,text=f"{i+1}.",font=(_FF,9,"bold"),
                     fg=prefix_colors[i],bg="#0A1828",width=2
                     ).pack(side=tk.LEFT,padx=(8,4),pady=3)
            lbl=tk.Label(f,textvariable=v,font=(_FF,9),fg=TEXT,bg="#0A1828",
                          anchor="w",wraplength=220)
            lbl.pack(side=tk.LEFT,fill=tk.X,expand=True,padx=(0,8),pady=3)
            self.line_lbls.append(lbl)

        # Stats table
        self._sh_inline(self.analysis_panel,"MOVE QUALITY")
        stats_f=tk.Frame(self.analysis_panel,bg="#0A1828",
                          highlightthickness=1,highlightbackground=BORDER)
        stats_f.pack(fill=tk.X,padx=10,pady=(18,4))
        stats_f.columnconfigure(1,weight=1); stats_f.columnconfigure(2,weight=1)

        # Header
        for col,txt,anchor in [(0,"",'w'),(1,"WHITE",'center'),(2,"BLACK",'center')]:
            tk.Label(stats_f,text=txt,font=(_FF,8,"bold"),fg=GOLD,
                     bg="#0A1828",width=10,anchor=anchor
                     ).grid(row=0,column=col,padx=4,pady=(4,2))

        self.stat_vars={}
        STAT_ROWS=[
            ("accuracy","Accuracy","#FFFFFF"),
            ("brilliant","Brilliant !! ✨","#FFD700"),
            ("great","Great !  🌟","#00CC55"),
            ("excellent","Excellent ✓","#44AA44"),
            ("good","Good","#AAAAAA"),
            ("opening","Opening 📖","#5588AA"),
            ("inaccuracy","Inaccuracy ?!","#FFAA44"),
            ("mistake","Mistake ?","#FF7700"),
            ("blunder","Blunder ??","#FF3333"),
        ]
        for row,(key,label,color) in enumerate(STAT_ROWS,1):
            bg="#0D0D22" if row%2==0 else "#0A1828"
            tk.Label(stats_f,text=label,font=(_FF,8),fg=color,
                     bg=bg,anchor="w",padx=6
                     ).grid(row=row,column=0,sticky="ew",pady=1)
            wv=tk.StringVar(value="—"); bv=tk.StringVar(value="—")
            tk.Label(stats_f,textvariable=wv,font=(_FF,9,"bold"),
                     fg=TEXT,bg=bg,width=8,anchor="center"
                     ).grid(row=row,column=1,pady=1)
            tk.Label(stats_f,textvariable=bv,font=(_FF,9,"bold"),
                     fg="#AAAAEE",bg=bg,width=8,anchor="center"
                     ).grid(row=row,column=2,pady=1)
            self.stat_vars[key]=(wv,bv)

        # Annotated move list
        self._sh_inline(self.analysis_panel,"ANNOTATED MOVES")
        amf=tk.Frame(self.analysis_panel,bg="#0A1828",
                      highlightthickness=1,highlightbackground=BORDER)
        amf.pack(fill=tk.BOTH,expand=True,padx=10,pady=(18,4))
        self.analysis_panel.pack_propagate(True)
        asb=tk.Scrollbar(amf,bg=PANEL_BG); asb.pack(side=tk.RIGHT,fill=tk.Y)
        self.ann_hist=tk.Text(amf,width=28,height=8,font=(_FF,10),
                               bg="#0D0D1E",fg="#CCCCCC",yscrollcommand=asb.set,
                               relief=tk.FLAT,state=tk.DISABLED,wrap=tk.WORD,
                               padx=4,pady=4)
        self.ann_hist.pack(fill=tk.BOTH,expand=True)
        asb.config(command=self.ann_hist.yview)
        for tag,col,font in [
            ("num",MUTED,None),("wmove","#FFFFFF",("Courier",10,"bold")),
            ("bmove","#AAAAEE",None),("blunder","#FF4444",("Courier",10,"bold")),
            ("mistake","#FF8844",None),("great","#66FF88",None),
            ("inaccuracy","#FFAA44",None),("opening","#88AABB",None),
            ("glyph_blunder","#FF3333",("Courier",10,"bold")),
            ("glyph_mistake","#FF8800",None),("glyph_inaccuracy","#FFAA33",None),
            ("glyph_great","#44FF88",None),("glyph_opening","#88AACC",None),
            ("highlight","#FFFFFF",("Courier",10,"bold")),
            ("cur_bg","#333366",None),
        ]:
            kw={"foreground":col}
            if font: kw["font"]=font
            self.ann_hist.tag_config(tag,**kw)
        self.ann_hist.tag_config("cur_bg",background="#2A2A55")

        # Back to game button
        tk.Button(self.analysis_panel,text="◀  Back to Game",
                  command=self._exit_review,font=(_FF,10,"bold"),
                  bg=ACCENT,fg=TEXT,relief=tk.FLAT,pady=8,cursor="hand2"
                  ).pack(fill=tk.X,padx=10,pady=(4,12))

    def _sh(self,parent,text,row):
        tk.Label(parent,text=text,font=(_FF,8,"bold"),fg=GOLD,bg=PANEL_BG,anchor="w"
                 ).grid(row=row,column=0,sticky="ew",padx=12,pady=(10,0))

    def _sh_inline(self,parent,text):
        f=tk.Frame(parent,bg=PANEL_BG); f.pack(fill=tk.X,padx=10,pady=(10,0))
        tk.Label(f,text=text,font=(_FF,8,"bold"),fg=GOLD,bg=PANEL_BG,anchor="w"
                 ).pack(side=tk.LEFT)
        tk.Frame(f,bg=BORDER,height=1).pack(side=tk.LEFT,fill=tk.X,expand=True,padx=(8,0),pady=4)

    def _card(self,parent,row):
        f=tk.Frame(parent,bg=PANEL_BG,highlightthickness=1,highlightbackground=BORDER)
        f.grid(row=row,column=0,sticky="nsew",padx=8,pady=(20,2)); return f

    def _btn(self,parent,text,cmd,color=ACCENT):
        b=tk.Button(parent,text=text,command=cmd,font=(_FF,10),
                  bg=color,fg=TEXT,activebackground=ACCENT,activeforeground=TEXT,
                  relief=tk.FLAT,bd=0,padx=12,pady=9,cursor="hand2",anchor="w")
        b.pack(fill=tk.X,padx=8,pady=3)
        # Hover effect
        def on_enter(e,btn=b,c=color): btn.config(bg=_lighten(c))
        def on_leave(e,btn=b,c=color): btn.config(bg=c)
        b.bind("<Enter>",on_enter); b.bind("<Leave>",on_leave)

    def _build_review_bar(self):
        for w in self.review_bar.winfo_children(): w.destroy()
        # Use a simple pack layout - no grid_remove glitch
        btn_cfg = dict(font=(_FF, 13), relief=tk.FLAT, bd=0,
                       padx=16, pady=5, cursor="hand2")
        self._rev_btn_start = tk.Button(self.review_bar, text="⏮",
            command=self._review_start, bg="#1C2A3A", fg=GOLD, **btn_cfg)
        self._rev_btn_prev  = tk.Button(self.review_bar, text="◀",
            command=self._review_prev,  bg="#1C2A3A", fg=TEXT,  **btn_cfg)
        self.review_lbl     = tk.Label (self.review_bar, text="",
            font=(_FF, 10, "bold"), fg=GOLD, bg=BG, width=16, anchor="center")
        self._rev_btn_next  = tk.Button(self.review_bar, text="▶",
            command=self._review_next,  bg="#1C2A3A", fg=TEXT,  **btn_cfg)
        self._rev_btn_end   = tk.Button(self.review_bar, text="⏭",
            command=self._review_end,   bg="#1C2A3A", fg=GOLD,  **btn_cfg)

        # Pack them — the bar is hidden by hiding the whole frame
        self._rev_btn_start.pack(side=tk.LEFT, padx=2)
        self._rev_btn_prev .pack(side=tk.LEFT, padx=2)
        self.review_lbl    .pack(side=tk.LEFT, padx=8, fill=tk.X, expand=True)
        self._rev_btn_next .pack(side=tk.LEFT, padx=2)
        self._rev_btn_end  .pack(side=tk.LEFT, padx=2)

    def _toggle_panel(self):
        if self.panel_visible:
            self.panel.grid_remove(); self.toggle_btn.config(text="▶")
        else:
            self.panel.grid(); self.toggle_btn.config(text="◀")
        self.panel_visible=not self.panel_visible
        self._on_resize()

    # =========================================================================
    #  NEW GAME
    # =========================================================================
    def _new_game(self):
        if self.ai_player: self.ai_player.quit()
        import random
        c=self.player_color_var.get()
        if c=="White":   self.human_color=chess.WHITE
        elif c=="Black": self.human_color=chess.BLACK
        else:            self.human_color=random.choice([chess.WHITE,chess.BLACK])
        self.flipped=(self.human_color==chess.BLACK)
        self.board,self.position_id=new_chess960_board()
        self.board_history=[self.board.copy()]
        self.move_list.clear(); self.move_sans.clear()
        self.selected_sq=None; self.legal_targets=[]
        self.last_move=None; self.game_over=False; self.ai_thinking=False
        self.drag_from=None; self.canvas.delete("drag")
        self._exit_review_silent()
        self.analysis_result=None; self._cache_len=-1

        depth=self.ai_depth_var.get()
        self.ai_player=AIPlayer(depth=depth,stockfish_depth=12,use_stockfish=True)
        self.eng_var.set(f"Engine: {self.ai_player.get_engine_name()}")

        side="White" if self.human_color==chess.WHITE else "Black"
        self.pos_label.config(
            text=f"SP-{self.position_id}  ·  Playing as {side}"
                 f"  ({'flipped' if self.flipped else 'normal'})")
        self._update_status(); self._draw_board()
        self._update_history(); self._update_captured()
        self._draw_eval_graph()
        if self.board.turn!=self.human_color: self.root.after(500,self._ai_move)

    # =========================================================================
    #  BOARD GEOMETRY
    # =========================================================================
    def _sq_size(self):
        w=max(8,self.canvas.winfo_width()); h=max(8,self.canvas.winfo_height())
        return max(40,min(w,h)//8)

    def _origin(self):
        w=max(1,self.canvas.winfo_width()); h=max(1,self.canvas.winfo_height())
        s=self._sq_size(); return (w-s*8)//2,(h-s*8)//2

    def _sq_xy(self,sq):
        f=chess.square_file(sq); r=chess.square_rank(sq)
        col=(7-f) if self.flipped else f
        row=r     if self.flipped else (7-r)
        s=self._sq_size(); ox,oy=self._origin()
        return ox+col*s,oy+row*s

    def _sq_center(self,sq):
        x,y=self._sq_xy(sq); s=self._sq_size(); return x+s//2,y+s//2

    def _xy_sq(self,px,py):
        s=self._sq_size(); ox,oy=self._origin()
        col=(px-ox)//s; row=(py-oy)//s
        if not(0<=col<=7 and 0<=row<=7): return None
        f=(7-col) if self.flipped else col
        r=row     if self.flipped else (7-row)
        return chess.square(f,r)

    def _on_resize(self):
        if self.review_mode:
            self._show_review()   # redraws board at correct review position
        else:
            self._draw_board()
        if self.analysis_result:
            self._draw_eval_graph(self.review_index if self.review_mode else None)

    # =========================================================================
    #  DRAWING
    # =========================================================================
    def _draw_board(self,overlay=None,arrows=None):
        self.canvas.delete("all")
        board=overlay if overlay is not None else self.board
        if board is None: return
        s=self._sq_size(); king_sq=board.king(board.turn) if board.is_check() else None

        for sq in chess.SQUARES:
            x0,y0=self._sq_xy(sq); x1,y1=x0+s,y0+s
            f=chess.square_file(sq); r=chess.square_rank(sq); light=(f+r)%2==1
            if overlay is None:
                if sq==king_sq:                                   bg=C_CHECK
                elif sq==self.selected_sq or sq==self.drag_from: bg=C_SEL_L if light else C_SEL_D
                elif self.last_move and sq in (self.last_move.from_square,self.last_move.to_square):
                    bg=C_LAST_L if light else C_LAST_D
                else: bg=C_LIGHT if light else C_DARK
            else: bg=C_LIGHT if light else C_DARK
            self.canvas.create_rectangle(x0,y0,x1,y1,fill=bg,outline="")
            lf=("Courier",max(7,s//9)); lc=C_DARK if light else C_LIGHT
            if (not self.flipped and f==0) or (self.flipped and f==7):
                self.canvas.create_text(x0+3,y0+3,text=str(r+1),font=lf,fill=lc,anchor="nw")
            if (not self.flipped and r==0) or (self.flipped and r==7):
                self.canvas.create_text(x1-3,y1-3,text="abcdefgh"[f],font=lf,fill=lc,anchor="se")
            if overlay is None and sq in self.legal_targets:
                tp=board.piece_at(sq)
                if tp and tp.color!=board.turn:
                    self.canvas.create_rectangle(x0+4,y0+4,x1-4,y1-4,outline="#404040",width=4,fill="")
                else:
                    cx,cy=x0+s//2,y0+s//2; rd=s//6
                    self.canvas.create_oval(cx-rd,cy-rd,cx+rd,cy+rd,fill="#404040",outline="")
            if sq==self.drag_from and overlay is None: continue
            piece=board.piece_at(sq)
            if piece: self._draw_piece(piece,x0+s//2,y0+s//2,s)

        if arrows:
            for fsq,tsq,col,width_factor in arrows:
                self._draw_arrow(fsq,tsq,col,s,width_factor)

        if self.drag_from is not None and overlay is None:
            piece=self.board.piece_at(self.drag_from)
            if piece: self._draw_piece(piece,self.drag_x,self.drag_y,int(s*1.1),tag="drag")

    def _draw_piece(self,piece,cx,cy,sq_size,tag=""):
        ch=UNI.get((piece.piece_type,piece.color),"?")
        fs=int(sq_size*0.72); font=("Segoe UI Symbol",fs)
        kw={"font":font,"anchor":"center"}
        if tag: kw["tags"]=tag
        oc="#1A1A1A" if piece.color==chess.WHITE else "#E8E8E8"
        fc="#FFFFFF"  if piece.color==chess.WHITE else "#111111"
        for dx,dy in [(-1,-1),(1,-1),(-1,1),(1,1),(0,-1),(0,1),(-1,0),(1,0)]:
            self.canvas.create_text(cx+dx,cy+dy,text=ch,fill=oc,**kw)
        self.canvas.create_text(cx,cy,text=ch,fill=fc,**kw)

    def _draw_arrow(self,fsq,tsq,color,sq_size,wf=1.0):
        x0,y0=self._sq_center(fsq); x1,y1=self._sq_center(tsq)
        w=max(4,int(sq_size//9*wf))
        self.canvas.create_line(x0,y0,x1,y1,fill=color,width=w,
                                 arrow=tk.LAST,arrowshape=(w*3,w*4,w),
                                 capstyle=tk.ROUND,joinstyle=tk.ROUND)

    # ── Eval graph ────────────────────────────────────────────────────────────
    def _draw_eval_graph(self, current_idx=None):
        self.graph_canvas.update_idletasks()
        W = max(1, self.graph_canvas.winfo_width())
        H = GRAPH_H
        self.graph_canvas.delete("all")

        if not self.analysis_result or not self.analysis_result.moves:
            self.graph_canvas.create_text(
                W//2, H//2,
                text="Play a game then click  📊 Analyse Game  to see the graph",
                font=(_FF, 9), fill=MUTED, anchor="center")
            return

        moves = self.analysis_result.moves
        n = len(moves)
        MID = H // 2
        PAD = 2
        CLAMP = 600

        # ── Backgrounds: white territory top, black territory bottom ──────────
        self.graph_canvas.create_rectangle(0, 0, W, MID, fill="#2A2A2A", outline="")
        self.graph_canvas.create_rectangle(0, MID, W, H, fill="#111111", outline="")
        # subtle grid lines
        for pct in [0.25, 0.75]:
            gy = int(H * pct)
            self.graph_canvas.create_line(0, gy, W, gy, fill="#333333", width=1, dash=(4,4))
        # cp labels
        self.graph_canvas.create_text(W-4, 4,    text="+6", font=(_FF,7), fill="#555555", anchor="ne")
        self.graph_canvas.create_text(W-4, H-4,  text="-6", font=(_FF,7), fill="#555555", anchor="se")

        def y_of(ev):
            ev = max(-CLAMP, min(CLAMP, ev))
            return int(MID - (ev / CLAMP) * (MID - PAD))

        def x_of(i):   # i = move index 0..n-1 → pixel
            return int(PAD + (i + 0.5) / n * (W - 2*PAD))

        evals = [m.eval_after for m in moves]

        # ── Filled area (two-colour: positive=teal, negative=red) ─────────────
        # Build full poly first, then split by sign using stacked rects approx
        pts_top = [(x_of(i), min(y_of(ev), MID)) for i, ev in enumerate(evals)]
        pts_bot = [(x_of(i), max(y_of(ev), MID)) for i, ev in enumerate(evals)]

        # White-advantage fill (above midline)
        poly_w = [0, MID]
        for x, y in pts_top: poly_w += [x, y]
        poly_w += [W, MID]
        if len(poly_w) >= 6:
            self.graph_canvas.create_polygon(poly_w, fill="#1A4A3A", outline="", smooth=True)

        # Black-advantage fill (below midline)
        poly_b = [0, MID]
        for x, y in pts_bot: poly_b += [x, y]
        poly_b += [W, MID]
        if len(poly_b) >= 6:
            self.graph_canvas.create_polygon(poly_b, fill="#4A1A1A", outline="", smooth=True)

        # ── Main eval line ─────────────────────────────────────────────────────
        line_pts = []
        for i, ev in enumerate(evals):
            line_pts += [x_of(i), y_of(ev)]
        if len(line_pts) >= 4:
            self.graph_canvas.create_line(
                line_pts, fill="#3DD68C", width=2, smooth=True, capstyle=tk.ROUND)

        # ── Detect and annotate turning points ────────────────────────────────
        # A turning point = eval swing > 150cp between consecutive moves
        SWING = 150
        for i in range(1, n):
            prev = evals[i-1]; curr = evals[i]
            swing = abs(curr - prev)
            if swing >= SWING:
                ma = moves[i]
                x = x_of(i); y = y_of(curr)
                col = CLS_BAR_COLOR.get(ma.classification, "#888888")
                # Outer glow ring
                r = 7 if swing > 300 else 5
                self.graph_canvas.create_oval(x-r-2, y-r-2, x+r+2, y+r+2,
                                               fill="", outline=col+"88", width=2)
                self.graph_canvas.create_oval(x-r, y-r, x+r, y+r,
                                               fill=col, outline="#000000", width=1)
                # Label for big swings
                if swing > 250:
                    lbl = MOVE_GLYPHS.get(ma.classification, "")
                    if lbl:
                        anchor = "s" if curr > 0 else "n"
                        dy = -10 if curr > 0 else 10
                        self.graph_canvas.create_text(
                            x, y+dy, text=lbl, font=(_FF, 9, "bold"),
                            fill=col, anchor=anchor)

        # ── Blunder/mistake dots (always shown regardless of swing) ────────────
        for i, ma in enumerate(moves):
            if ma.classification in ("blunder", "mistake"):
                x = x_of(i); y = y_of(ma.eval_after)
                col = CLS_BAR_COLOR.get(ma.classification, "#FF4444")
                self.graph_canvas.create_oval(x-5, y-5, x+5, y+5,
                                               fill=col, outline="#000000", width=1)

        # ── Current position vertical marker ──────────────────────────────────
        if current_idx is not None and 0 < current_idx <= n:
            x = x_of(current_idx - 1)
            self.graph_canvas.create_line(x, 0, x, H, fill=GOLD, width=2, dash=(3,3))
            # Show eval at cursor
            ev = evals[current_idx-1]
            ev_str = f"{ev/100:+.2f}" if abs(ev)<9000 else ("#" if ev>0 else "-#")
            anchor = "nw" if x < W//2 else "ne"
            self.graph_canvas.create_text(
                x + (6 if anchor=="nw" else -6), 3,
                text=ev_str, font=(_FF, 8, "bold"),
                fill=GOLD, anchor=anchor)

        # ── Zero line ─────────────────────────────────────────────────────────
        self.graph_canvas.create_line(0, MID, W, MID, fill="#555555", width=1)

        # ── Side labels ───────────────────────────────────────────────────────
        self.graph_canvas.create_text(4, 4,   text="▲ White", font=(_FF,7), fill="#888888", anchor="nw")
        self.graph_canvas.create_text(4, H-4, text="▼ Black", font=(_FF,7), fill="#888888", anchor="sw")

        # ── Click to seek ─────────────────────────────────────────────────────
        def on_graph_click(event):
            if not self.review_mode or n == 0: return
            frac = event.x / max(1, W)
            idx = max(0, min(n, round(frac * n)))
            self.review_index = idx
            self._show_review()

        self.graph_canvas.bind("<Button-1>", on_graph_click)

    # ── Eval bar ──────────────────────────────────────────────────────────────
    def _draw_eval_bar(self,eval_cp,cls):
        self.eval_bar_canvas.update_idletasks()
        W=max(1,self.eval_bar_canvas.winfo_width()); H=18
        self.eval_bar_canvas.delete("all")
        clamped=max(-800,min(800,eval_cp))
        frac=(clamped+800)/1600.0
        mid=int(W*frac)
        self.eval_bar_canvas.create_rectangle(0,0,mid,H,fill="#DDDDDD",outline="")
        self.eval_bar_canvas.create_rectangle(mid,0,W,H,fill="#222222",outline="")
        self.eval_bar_canvas.create_line(W//2,0,W//2,H,fill="#888888",width=1)
        if abs(eval_cp)>=9000:
            txt="#" if eval_cp>0 else "-#"
        else:
            txt=f"{eval_cp/100:+.2f}"
        col=EVAL_COLORS.get(cls,TEXT)
        sym=MOVE_GLYPHS.get(cls,"")
        self.eval_bar_lbl.config(text=f"Evaluation: {txt}  {CLASSIFICATION_SYMBOLS.get(cls,'')}",fg=col)

    # =========================================================================
    #  MOUSE
    # =========================================================================
    def _on_press(self,event):
        if self.review_mode or self.game_over or self.ai_thinking: return
        if self.board.turn!=self.human_color: return
        sq=self._xy_sq(event.x,event.y)
        if sq is None: return
        piece=self.board.piece_at(sq)
        if self.selected_sq is not None and sq in self.legal_targets:
            mv=self._find_move(self.selected_sq,sq)
            if mv: self._do_human_move(mv); return
        if piece and piece.color==self.human_color:
            self.selected_sq=sq; self.drag_from=sq
            self.drag_x,self.drag_y=event.x,event.y
            self.legal_targets=[m.to_square for m in self.board.legal_moves if m.from_square==sq]
        else:
            self.selected_sq=None; self.drag_from=None; self.legal_targets=[]
        self._draw_board()

    def _on_drag(self,event):
        if self.drag_from is None: return
        self.drag_x,self.drag_y=event.x,event.y; self._draw_board()

    def _on_release(self,event):
        if self.drag_from is None: return
        from_sq=self.drag_from; to_sq=self._xy_sq(event.x,event.y)
        fx,fy=self._sq_xy(from_sq); s=self._sq_size()
        was_drag=abs(event.x-(fx+s//2))>8 or abs(event.y-(fy+s//2))>8
        self.drag_from=None; self.canvas.delete("drag")
        if to_sq is not None and to_sq!=from_sq and to_sq in self.legal_targets:
            mv=self._find_move(from_sq,to_sq)
            if mv: self._do_human_move(mv); return
        if was_drag: self.selected_sq=None; self.legal_targets=[]
        self._draw_board()

    def _do_human_move(self,move):
        self.selected_sq=None; self.legal_targets=[]
        self.drag_from=None; self.canvas.delete("drag")
        self._execute_move(move); self._draw_board()
        if not self.game_over: self.root.after(150,self._ai_move)

    def _find_move(self,from_sq,to_sq):
        mvs=[m for m in self.board.legal_moves if m.from_square==from_sq and m.to_square==to_sq]
        if not mvs: return None
        if len(mvs)==1: return mvs[0]
        promo=self._ask_promotion()
        for m in mvs:
            if m.promotion==promo: return m
        return mvs[0]

    def _ask_promotion(self):
        dlg=tk.Toplevel(self.root); dlg.title("Promote to:")
        dlg.configure(bg=BG); dlg.resizable(False,False); dlg.grab_set()
        result=[chess.QUEEN]
        for txt,pt in [("♕ Queen",chess.QUEEN),("♖ Rook",chess.ROOK),
                       ("♗ Bishop",chess.BISHOP),("♘ Knight",chess.KNIGHT)]:
            tk.Button(dlg,text=txt,font=(_FF,16),bg=CARD_BG,fg=TEXT,
                      relief=tk.FLAT,padx=10,pady=8,
                      command=lambda p=pt:[result.__setitem__(0,p),dlg.destroy()]
                      ).pack(side=tk.LEFT,padx=6,pady=14)
        self.root.wait_window(dlg); return result[0]

    # =========================================================================
    #  MOVE EXECUTION
    # =========================================================================
    def _execute_move(self,move):
        san=self.board.san(move)
        self.board.push(move)
        self.board_history.append(self.board.copy())   # history[i] = board after move i
        self.move_list.append(move); self.move_sans.append(san)
        self.last_move=move; self._update_captured()
        self._update_history(); self._check_game_over(); self._update_status()

    def _undo_move(self):
        if len(self.move_list)<2 or self.ai_thinking: return
        for _ in range(min(2,len(self.move_list))):
            self.board.pop(); self.move_list.pop()
            self.move_sans.pop(); self.board_history.pop()
        self.last_move=self.move_list[-1] if self.move_list else None
        self.game_over=False; self.selected_sq=None; self.legal_targets=[]
        self.drag_from=None; self.canvas.delete("drag")
        self.analysis_result=None; self._cache_len=-1
        self._update_history(); self._update_captured()
        self._update_status(); self._draw_board()

    def _flip_board(self):
        self.flipped=not self.flipped
        self.selected_sq=None; self.legal_targets=[]
        self.drag_from=None; self.canvas.delete("drag")
        self._draw_board()

    def _resign(self):
        if self.game_over or not self.move_list: return
        if not messagebox.askyesno("Resign","Are you sure you want to resign?"): return
        self.game_over=True
        winner="Black" if self.human_color==chess.WHITE else "White"
        msg=f"{winner} wins by resignation!"
        self.status_var.set(msg)
        messagebox.showinfo("Resigned",f"{msg}\n\nClick  📊 Analyse Game  for analysis.")

    # =========================================================================
    #  AI
    # =========================================================================
    def _ai_move(self):
        if self.game_over or self.board.turn==self.human_color: return
        self.ai_thinking=True; self.think_var.set("⏳  AI thinking…")
        self.root.update_idletasks()
        def run(): self.ai_queue.put(self.ai_player.get_best_move(self.board))
        threading.Thread(target=run,daemon=True).start()
        self.root.after(100,self._poll_ai)

    def _poll_ai(self):
        try:
            move=self.ai_queue.get_nowait()
            self.ai_thinking=False; self.think_var.set("")
            if move and not self.game_over:
                self._execute_move(move); self._draw_board()
        except queue.Empty:
            self.root.after(100,self._poll_ai)

    # =========================================================================
    #  STATUS
    # =========================================================================
    def _check_game_over(self):
        if not self.board.is_game_over(): return
        self.game_over=True
        o=self.board.outcome()
        if o and o.winner==chess.WHITE:   msg="White wins!  ♔"
        elif o and o.winner==chess.BLACK: msg="Black wins!  ♚"
        else:
            term=o.termination.name.replace("_"," ").title() if o else ""
            msg=f"Draw  —  {term}"
        self.status_var.set(msg)
        self.root.after(600,lambda:messagebox.showinfo(
            "Game Over",f"{msg}\n\nClick  📊 Analyse Game  for analysis."))

    def _update_status(self):
        if self.game_over or self.ai_thinking: return
        whose="White" if self.board.turn==chess.WHITE else "Black"
        chk="  ⚠ CHECK!" if self.board.is_check() else ""
        if self.board.turn==self.human_color:
            self.status_var.set(f"Your turn  ({whose}){chk}")
        else:
            self.status_var.set(f"{whose} to move{chk}")

    # =========================================================================
    #  HISTORY + CAPTURED
    # =========================================================================
    def _update_history(self,box=None):
        b=box or self.hist
        b.config(state=tk.NORMAL); b.delete("1.0",tk.END)
        for i in range(0,len(self.move_sans),2):
            num=i//2+1
            b.insert(tk.END,f"{num:>3}. ","num")
            wtag="wmove"; glyph=""
            if self.analysis_result and i<len(self.analysis_result.moves):
                ma=self.analysis_result.moves[i]
                wtag=CLS_TAG.get(ma.classification,"wmove")
                glyph=MOVE_GLYPHS.get(ma.classification,"")
            b.insert(tk.END,f"{self.move_sans[i]:<7}",wtag)
            if glyph:
                gtag=f"glyph_{CLS_TAG.get(self.analysis_result.moves[i].classification if self.analysis_result else '','')}" if self.analysis_result else "num"
                b.insert(tk.END,f"{glyph:<3}",gtag if gtag in ("glyph_blunder","glyph_mistake","glyph_inaccuracy","glyph_great","glyph_opening") else "num")
            else:
                b.insert(tk.END,"   ")
            if i+1<len(self.move_sans):
                btag="bmove"; bg2=""
                if self.analysis_result and i+1<len(self.analysis_result.moves):
                    ma2=self.analysis_result.moves[i+1]
                    btag=CLS_TAG.get(ma2.classification,"bmove")
                    bg2=MOVE_GLYPHS.get(ma2.classification,"")
                b.insert(tk.END,f"{self.move_sans[i+1]:<7}",btag)
                if bg2:
                    gtag2=f"glyph_{CLS_TAG.get(self.analysis_result.moves[i+1].classification,'')}" if self.analysis_result else "num"
                    b.insert(tk.END,f"{bg2:<3}",gtag2 if gtag2 in ("glyph_blunder","glyph_mistake","glyph_inaccuracy","glyph_great","glyph_opening") else "num")
                else:
                    b.insert(tk.END,"   ")
            b.insert(tk.END,"\n")
        b.config(state=tk.DISABLED); b.see(tk.END)

    def _update_captured(self):
        if not self.board: return
        SYMS={chess.PAWN:("♟","♙"),chess.KNIGHT:("♞","♘"),
              chess.BISHOP:("♝","♗"),chess.ROOK:("♜","♖"),chess.QUEEN:("♛","♕")}
        START={chess.PAWN:8,chess.KNIGHT:2,chess.BISHOP:2,chess.ROOK:2,chess.QUEEN:1}
        cnt={pt:{chess.WHITE:0,chess.BLACK:0} for pt in SYMS}
        for sq in chess.SQUARES:
            p=self.board.piece_at(sq)
            if p and p.piece_type in cnt: cnt[p.piece_type][p.color]+=1
        wt=bt=""
        for pt,(bs,ws) in SYMS.items():
            wt+=bs*max(0,START[pt]-cnt[pt][chess.WHITE])
            bt+=ws*max(0,START[pt]-cnt[pt][chess.BLACK])
        self.cap_w.set(wt or "—"); self.cap_b.set(bt or "—")

    # =========================================================================
    #  ANALYSIS
    # =========================================================================
    def _start_analysis(self):
        if not self.move_list: messagebox.showinfo("Analysis","No moves yet."); return
        if self.analysis_result is not None and self._cache_len==len(self.move_list):
            self._enter_review(); return

        prog=tk.Toplevel(self.root); prog.title("Analysing…")
        prog.configure(bg=BG); prog.resizable(False,False); prog.grab_set()
        tk.Label(prog,text="Analysing game…",font=(_FF,12),fg=TEXT,bg=BG
                 ).pack(padx=28,pady=(18,6))
        tk.Label(prog,text="Uses built-in engine  ·  No Stockfish needed",
                 font=(_FF,9),fg=MUTED,bg=BG).pack(padx=28,pady=(0,8))
        pval=tk.DoubleVar()
        ttk.Progressbar(prog,variable=pval,maximum=100,length=380
                        ).pack(padx=28,pady=(0,6))
        plbl=tk.StringVar(value="0 / 0")
        tk.Label(prog,textvariable=plbl,font=(_FF,9),fg=MUTED,bg=BG
                 ).pack(pady=(0,18))

        def on_prog(c,t):
            pval.set(c/t*100); plbl.set(f"{c} / {t} moves")
            prog.update_idletasks()

        def run():
            sf=self.ai_player.stockfish if self.ai_player else None
            # board_history[0]=initial, board_history[i]=after move i-1
            # analysis needs board BEFORE each move = history[0..n-1]
            pre_move_states = self.board_history[:-1]   # drop last (after final move)
            res=analyze_game(pre_move_states, self.move_list, self.move_sans,
                             stockfish=sf if (sf and sf.engine) else None,
                             on_progress=on_prog)
            self.ai_queue.put(("analysis",res))

        threading.Thread(target=run,daemon=True).start()

        def poll():
            try:
                item=self.ai_queue.get_nowait()
                if isinstance(item,tuple) and item[0]=="analysis":
                    self.analysis_result=item[1]
                    self._cache_len=len(self.move_list)
                    prog.destroy(); print_analysis(self.analysis_result)
                    self._update_history()
                    self._enter_review()
                else:
                    self.ai_queue.put(item); self.root.after(100,poll)
            except queue.Empty:
                self.root.after(100,poll)
        self.root.after(100,poll)

    # ── Review ────────────────────────────────────────────────────────────────
    def _enter_review(self):
        self.review_mode  = True
        self.review_index = 0
        # Swap panels
        self.game_panel.pack_forget()
        self.analysis_panel.pack(fill=tk.BOTH, expand=True)
        self.review_bar.grid()       # show the nav bar frame
        self._populate_stats()
        self._update_history(self.ann_hist)
        self._draw_eval_graph()
        self._show_review()

    def _exit_review(self):
        self.review_mode = False
        self.analysis_panel.pack_forget()
        self.game_panel.pack(fill=tk.BOTH, expand=True)
        self.review_bar.grid_remove()   # hide nav bar
        self._draw_board()

    def _exit_review_silent(self):
        self.review_mode = False
        try:
            self.analysis_panel.pack_forget()
            self.game_panel.pack(fill=tk.BOTH, expand=True)
            self.review_bar.grid_remove()
        except Exception:
            pass

    def _populate_stats(self):
        if not self.analysis_result: return
        a=self.analysis_result
        data={
            "accuracy":(f"{a.white_accuracy:.1f}%",f"{a.black_accuracy:.1f}%"),
            "brilliant":(str(a.white_brilliant),str(a.black_brilliant)),
            "great":(str(a.white_great),str(a.black_great)),
            "excellent":(str(a.white_excellent),str(a.black_excellent)),
            "good":(str(a.white_good),str(a.black_good)),
            "opening":(str(sum(1 for m in a.moves if m.color=="White" and m.classification=="opening"),),
                       str(sum(1 for m in a.moves if m.color=="Black" and m.classification=="opening"))),
            "inaccuracy":(str(a.white_inaccuracies),str(a.black_inaccuracies)),
            "mistake":(str(a.white_mistakes),str(a.black_mistakes)),
            "blunder":(str(a.white_blunders),str(a.black_blunders)),
        }
        for key,(wv,bv) in self.stat_vars.items():
            vals=data.get(key,("—","—"))
            if isinstance(vals[0],tuple): vals=(vals[0][0],vals[1])
            wv.set(vals[0]); bv.set(vals[1])

    def _show_review(self):
        if not self.analysis_result: return
        idx   = self.review_index
        total = len(self.move_list)

        # board_history[0]=initial, board_history[i]=after move i-1
        # At review idx: we want position AFTER idx moves played
        if idx == 0:
            b = self.board_history[0].copy()
        else:
            b = self.board_history[idx].copy()    # after move idx-1

        arrows=[]; cls="unknown"; eval_cp=0.0

        if idx>0 and idx-1<len(self.analysis_result.moves):
            ma=self.analysis_result.moves[idx-1]
            cls=ma.classification; eval_cp=ma.eval_after
            col=ARROW_COLORS.get(cls,"#888888")
            mv=self.move_list[idx-1]
            arrows.append((mv.from_square,mv.to_square,col,1.0))
            # Best move in green (thinner) if different and bad
            if (ma.best_move_uci and cls in ("blunder","mistake","inaccuracy")
                    and ma.best_move_uci!=mv.uci()):
                try:
                    bm=chess.Move.from_uci(ma.best_move_uci)
                    arrows.insert(0,(bm.from_square,bm.to_square,"#00EE55",0.7))
                except: pass
            # Update move info
            sym=CLASSIFICATION_SYMBOLS.get(cls,"")
            glyph=MOVE_GLYPHS.get(cls,"")
            self.cur_move_var.set(
                f"Move {ma.move_number} ({ma.color})  {ma.move_san} {glyph}\n"
                f"{cls.upper()}   eval {ma.comment}   loss {ma.cp_loss/100:.2f}p")
            # Engine lines
            for i2,(lv,tm) in enumerate(zip(self.line_vars, ma.top_moves)):
                ev_str = f"{tm.eval_cp/100:+.2f}"
                lbl="Best" if i2==0 else ""
                lv.set(f"{tm.san:<8} {ev_str}  {lbl}")
            for i2 in range(len(ma.top_moves),3):
                self.line_vars[i2].set("—")
        elif idx==0:
            self.cur_move_var.set("Start position")
            for lv in self.line_vars: lv.set("—")
            if self.analysis_result.moves:
                eval_cp=self.analysis_result.moves[0].eval_before

        self.review_lbl.config(text=f"Move {idx}/{total}")
        self._draw_board(overlay=b,arrows=arrows)
        self._draw_eval_bar(eval_cp,cls)
        self._draw_eval_graph(current_idx=idx)
        # Highlight current move in annotated history
        self._highlight_ann_hist(idx)

    def _highlight_ann_hist(self,idx):
        """Scroll ann_hist to the current move and tag it."""
        self.ann_hist.config(state=tk.NORMAL)
        self.ann_hist.tag_remove("cur_bg","1.0",tk.END)
        if idx>0:
            half=idx-1; full=half//2; is_black=half%2==1
            line_no=full+1
            self.ann_hist.see(f"{line_no}.0")
        self.ann_hist.config(state=tk.DISABLED)

    def _review_start(self):
        self.review_index = 0
        self._show_review()

    def _review_end(self):
        self.review_index = len(self.move_list)
        self._show_review()

    def _review_prev(self):
        if self.review_index > 0:
            self.review_index -= 1
        self._show_review()

    def _review_next(self):
        if self.review_index < len(self.move_list):
            self.review_index += 1
        self._show_review()

    # =========================================================================
    #  PGN
    # =========================================================================
    def _save_pgn(self):
        if not self.move_list: messagebox.showinfo("Save PGN","No moves."); return
        fn=filedialog.asksaveasfilename(defaultextension=".pgn",
           filetypes=[("PGN","*.pgn"),("All","*.*")],
           initialfile=f"chess960_SP{self.position_id}.pgn")
        if fn:
            save_pgn(self.board,self.move_list,self.move_sans,
                     self.position_id,self.analysis_result,fn)
            messagebox.showinfo("Saved",f"Saved to:\n{fn}")

    def on_close(self):
        if self.ai_player: self.ai_player.quit()
        self.root.destroy()