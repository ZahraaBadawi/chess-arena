"""
Chess engine package.
- move_validator : server-side legality checks (python-chess)
- game_rules     : end-of-game rules (automatic vs claimable draws, timeout, resignation)
- board_manager  : FEN / SAN / UCI / PGN helpers
- evaluation     : static evaluation function (educational)
- minimax_engine : Minimax + Alpha-Beta educational AI
- stockfish_engine: UCI wrapper for Stockfish
"""
