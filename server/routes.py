from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse

from server.app import CLIENT_DIR, app, game_manager


@app.get("/")
async def index():
    return FileResponse(CLIENT_DIR / "index.html")


@app.get("/game/{game_id}")
async def game_page(game_id: str):
    game = game_manager.games.get(game_id.upper())
    if not game:
        return JSONResponse({"error": "Game not found"}, status_code=404)
    return FileResponse(CLIENT_DIR / "game.html")


@app.get("/api/state/{game_id}")
async def game_state(game_id: str, request: Request):
    game = game_manager.games.get(game_id.upper())
    if not game:
        return JSONResponse({"error": "Game not found"}, status_code=404)

    token = request.query_params.get("token")
    player = game.get_player_by_token(token) if token else None

    state = {
        "game_id": game.game_id,
        "phase": game.phase.value,
        "current_round": game.current_round,
        "players": [
            {
                "name": p.name,
                "is_host": p.is_host,
                "is_alive": p.is_alive,
                "is_connected": p.is_connected,
            }
            for p in game.players
        ],
        "settings": {
            "num_undercover": game.settings.num_undercover,
            "num_mr_white": game.settings.num_mr_white,
            "vote_type": game.settings.vote_type.value,
            "turn_timer": game.settings.turn_timer,
            "discussion_timer": game.settings.discussion_timer,
        },
        "clue_history": game.clue_history,
        "chat_history": [
            {
                "id": m.id,
                "player_name": m.player_name,
                "message": m.message,
                "timestamp": m.timestamp,
                "type": m.type.value,
            }
            for m in game.chat_history
        ],
    }

    if player and game.phase != game.phase.LOBBY:
        state["your_role"] = player.role.value if player.role else None
        state["your_word"] = player.word

    if game.phase == game.phase.CLUE:
        current_sid = game_manager.get_current_turn_sid(game)
        current_player = game.get_player_by_sid(current_sid) if current_sid else None
        state["current_turn"] = current_player.name if current_player else None
        state["turn_order"] = [
            game_manager._get_player_name(game, sid)
            for sid in game.turn_order
        ]

    if game.phase == game.phase.FINISHED:
        state["game_over"] = game_manager.get_game_over_data(game)

    return JSONResponse(state)
