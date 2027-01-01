from dataclasses import asdict

from server.app import game_manager, sio
from server.constants import ClientEvent, GamePhase, ServerEvent, VoteType


@sio.event
async def connect(sid, environ):
    print(f"Connected: {sid}")


@sio.event
async def disconnect(sid):
    result = game_manager.disconnect_player(sid)
    if result:
        game, player = result
        await sio.emit(
            ServerEvent.PLAYER_DISCONNECTED,
            {"player_name": player.name},
            room=game.game_id,
        )


@sio.on(ClientEvent.JOIN_GAME)
async def handle_join_game(sid, data):
    game_id = data.get("game_id", "").strip().upper()
    player_name = data.get("player_name", "").strip()
    token = data.get("token")

    if not game_id or not player_name:
        await sio.emit(ServerEvent.ERROR, {"message": "Game ID and name are required"}, to=sid)
        return

    try:
        if token:
            game, player = game_manager.reconnect_player(game_id, sid, token)
            await sio.enter_room(sid, game.game_id)
            await _send_chat_history(sid, game)
            await sio.emit(
                ServerEvent.PLAYER_RECONNECTED,
                {"player_name": player.name},
                room=game.game_id,
            )
        else:
            game, player = game_manager.join_game(game_id, sid, player_name)
            await sio.enter_room(sid, game.game_id)
            await _send_chat_history(sid, game)

        await sio.emit(
            ServerEvent.LOBBY_UPDATE,
            game_manager.get_lobby_data(game),
            room=game.game_id,
        )
        await sio.emit(
            "join_success",
            {"token": player.token, "player_name": player.name, "is_host": player.is_host},
            to=sid,
        )

        if game.phase != GamePhase.LOBBY:
            await _send_rejoin_state(sid, game, player)

    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on("create_game")
async def handle_create_game(sid, data):
    host_name = data.get("player_name", "").strip()
    if not host_name:
        await sio.emit(ServerEvent.ERROR, {"message": "Name is required"}, to=sid)
        return

    game = game_manager.create_game(sid, host_name)
    await sio.enter_room(sid, game.game_id)

    host = game.players[0]
    await sio.emit(
        "join_success",
        {
            "token": host.token,
            "player_name": host.name,
            "is_host": True,
            "game_id": game.game_id,
        },
        to=sid,
    )
    await sio.emit(
        ServerEvent.LOBBY_UPDATE,
        game_manager.get_lobby_data(game),
        room=game.game_id,
    )


@sio.on("update_settings")
async def handle_update_settings(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        await sio.emit(ServerEvent.ERROR, {"message": "Game not found"}, to=sid)
        return
    if game.host_id != sid:
        await sio.emit(ServerEvent.ERROR, {"message": "Only the host can change settings"}, to=sid)
        return

    try:
        game_manager.update_settings(game, data)
        await sio.emit(
            ServerEvent.LOBBY_UPDATE,
            game_manager.get_lobby_data(game),
            room=game.game_id,
        )
    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.START_GAME)
async def handle_start_game(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        await sio.emit(ServerEvent.ERROR, {"message": "Game not found"}, to=sid)
        return
    if game.host_id != sid:
        await sio.emit(ServerEvent.ERROR, {"message": "Only the host can start the game"}, to=sid)
        return

    try:
        player_data = game_manager.start_game(game)
        for player in game.players:
            await sio.emit(
                ServerEvent.GAME_START,
                player_data[player.sid],
                to=player.sid,
            )

        current_sid = game_manager.get_current_turn_sid(game)
        current_player = game.get_player_by_sid(current_sid)
        await sio.emit(
            ServerEvent.PHASE_CHANGE,
            {"phase": GamePhase.CLUE.value},
            room=game.game_id,
        )
        await sio.emit(
            ServerEvent.TURN_UPDATE,
            {
                "current_player": current_player.name,
                "timer": game.settings.turn_timer,
            },
            room=game.game_id,
        )
    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.SUBMIT_CLUE)
async def handle_submit_clue(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return

    try:
        clue = data.get("clue", "").strip()
        entry = game_manager.submit_clue(game, sid, clue)
        await sio.emit(
            ServerEvent.CLUE_SUBMITTED,
            {"player_name": entry["player_name"], "clue": entry["clue"], "round": entry["round"]},
            room=game.game_id,
        )

        if game.phase == GamePhase.DISCUSSION:
            await sio.emit(
                ServerEvent.PHASE_CHANGE,
                {
                    "phase": GamePhase.DISCUSSION.value,
                    "timer": game.settings.discussion_timer,
                },
                room=game.game_id,
            )
        else:
            next_sid = game_manager.get_current_turn_sid(game)
            next_player = game.get_player_by_sid(next_sid)
            await sio.emit(
                ServerEvent.TURN_UPDATE,
                {
                    "current_player": next_player.name,
                    "timer": game.settings.turn_timer,
                },
                room=game.game_id,
            )
    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.END_DISCUSSION)
async def handle_end_discussion(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return
    if game.host_id != sid:
        await sio.emit(ServerEvent.ERROR, {"message": "Only the host can end discussion"}, to=sid)
        return

    try:
        game_manager.end_discussion(game)
        vote_data = {"phase": GamePhase.VOTING.value, "vote_type": game.settings.vote_type.value}
        if game.settings.vote_type == VoteType.SEQUENTIAL:
            first_voter = game.get_player_by_sid(game.vote_order[0])
            vote_data["current_voter"] = first_voter.name
        await sio.emit(ServerEvent.PHASE_CHANGE, vote_data, room=game.game_id)
    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.CAST_VOTE)
async def handle_cast_vote(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return

    try:
        target_name = data.get("target_name")
        target_player = game.get_player_by_name(target_name)
        if not target_player:
            await sio.emit(ServerEvent.ERROR, {"message": "Player not found"}, to=sid)
            return
        target_sid = target_player.sid
        result = game_manager.cast_vote(game, sid, target_sid)

        if game.settings.vote_type == VoteType.SEQUENTIAL:
            voter = game.get_player_by_sid(sid)
            target = target_player
            await sio.emit(
                ServerEvent.VOTE_CAST,
                {"voter_name": voter.name, "target_name": target.name},
                room=game.game_id,
            )

            if not result and game.current_vote_index < len(game.vote_order):
                next_voter = game.get_player_by_sid(game.vote_order[game.current_vote_index])
                await sio.emit(
                    ServerEvent.TURN_UPDATE,
                    {"current_voter": next_voter.name},
                    room=game.game_id,
                )
        else:
            alive_count = len(game.get_alive_player_sids())
            voted_count = len(game.votes)
            await sio.emit(
                "vote_progress",
                {"voted": voted_count, "total": alive_count},
                room=game.game_id,
            )

        if result:
            await _handle_vote_result(game, result)

    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.MR_WHITE_GUESS)
async def handle_mr_white_guess(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return

    try:
        guess = data.get("guess", "").strip()
        result = game_manager.handle_mr_white_guess(game, guess)
        await sio.emit(ServerEvent.MR_WHITE_RESULT, result, room=game.game_id)

        if game.phase == GamePhase.FINISHED:
            await sio.emit(
                ServerEvent.GAME_OVER,
                game_manager.get_game_over_data(game),
                room=game.game_id,
            )
        elif game.phase == GamePhase.CLUE:
            await _emit_new_round(game)

    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.SEND_CHAT)
async def handle_send_chat(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return

    try:
        message = data.get("message", "")
        chat_msg = game_manager.add_chat_message(game, sid, message)
        await sio.emit(
            ServerEvent.CHAT_MESSAGE,
            {
                "id": chat_msg.id,
                "player_name": chat_msg.player_name,
                "message": chat_msg.message,
                "timestamp": chat_msg.timestamp,
                "type": chat_msg.type.value,
            },
            room=game.game_id,
        )
    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.KICK_PLAYER)
async def handle_kick_player(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return
    if game.host_id != sid:
        await sio.emit(ServerEvent.ERROR, {"message": "Only the host can kick players"}, to=sid)
        return
    if game.phase != GamePhase.LOBBY:
        await sio.emit(ServerEvent.ERROR, {"message": "Can only kick in lobby"}, to=sid)
        return

    try:
        target_name = data.get("target_name")
        target = game.get_player_by_name(target_name)
        if not target:
            await sio.emit(ServerEvent.ERROR, {"message": "Player not found"}, to=sid)
            return
        target_sid = target.sid
        player = game_manager.remove_player(game, target_sid)
        await sio.emit(ServerEvent.ERROR, {"message": "You were kicked"}, to=target_sid)
        await sio.emit(
            ServerEvent.LOBBY_UPDATE,
            game_manager.get_lobby_data(game),
            room=game.game_id,
        )
    except ValueError as e:
        await sio.emit(ServerEvent.ERROR, {"message": str(e)}, to=sid)


@sio.on(ClientEvent.NEW_GAME)
async def handle_new_game(sid, data):
    game = game_manager.get_game_by_sid(sid)
    if not game:
        return
    if game.host_id != sid:
        await sio.emit(ServerEvent.ERROR, {"message": "Only the host can reset"}, to=sid)
        return

    game_manager.reset_game(game)
    await sio.emit(
        ServerEvent.LOBBY_UPDATE,
        game_manager.get_lobby_data(game),
        room=game.game_id,
    )
    await sio.emit(
        ServerEvent.PHASE_CHANGE,
        {"phase": GamePhase.LOBBY.value},
        room=game.game_id,
    )


async def _handle_vote_result(game, result):
    await sio.emit(ServerEvent.VOTE_RESULT, result, room=game.game_id)

    if result.get("tied"):
        game_manager.end_discussion(game)
        await sio.emit(
            ServerEvent.PHASE_CHANGE,
            {"phase": GamePhase.VOTING.value, "vote_type": game.settings.vote_type.value, "revote": True},
            room=game.game_id,
        )
        return

    if result.get("mr_white_guess"):
        eliminated = result["eliminated"]
        mr_white_sid = eliminated["sid"]
        await sio.emit(
            ServerEvent.PHASE_CHANGE,
            {"phase": GamePhase.MR_WHITE_GUESS.value},
            room=game.game_id,
        )
        await sio.emit(ServerEvent.MR_WHITE_PROMPT, {}, to=mr_white_sid)
        return

    if result.get("game_over"):
        await sio.emit(
            ServerEvent.GAME_OVER,
            game_manager.get_game_over_data(game),
            room=game.game_id,
        )
        return

    await _emit_new_round(game)


async def _emit_new_round(game):
    current_sid = game_manager.get_current_turn_sid(game)
    current_player = game.get_player_by_sid(current_sid)
    await sio.emit(
        ServerEvent.PHASE_CHANGE,
        {"phase": GamePhase.CLUE.value, "round": game.current_round},
        room=game.game_id,
    )
    await sio.emit(
        ServerEvent.TURN_UPDATE,
        {
            "current_player": current_player.name,
            "timer": game.settings.turn_timer,
        },
        room=game.game_id,
    )


async def _send_chat_history(sid, game):
    if game.chat_history:
        await sio.emit(
            ServerEvent.CHAT_HISTORY,
            {
                "messages": [
                    {
                        "id": m.id,
                        "player_name": m.player_name,
                        "message": m.message,
                        "timestamp": m.timestamp,
                        "type": m.type.value,
                    }
                    for m in game.chat_history
                ]
            },
            to=sid,
        )


async def _send_rejoin_state(sid, game, player):
    turn_order_names = [
        game_manager._get_player_name(game, s) for s in game.turn_order
    ]
    await sio.emit(
        ServerEvent.GAME_START,
        {
            "role": player.role.value if player.role else None,
            "word": player.word,
            "turn_order": turn_order_names,
        },
        to=sid,
    )
    await sio.emit(
        ServerEvent.PHASE_CHANGE,
        {"phase": game.phase.value, "round": game.current_round},
        to=sid,
    )
    for entry in game.clue_history:
        await sio.emit(
            ServerEvent.CLUE_SUBMITTED,
            {"player_name": entry["player_name"], "clue": entry["clue"], "round": entry["round"]},
            to=sid,
        )
    if game.phase == GamePhase.CLUE:
        current_sid = game_manager.get_current_turn_sid(game)
        current_player = game.get_player_by_sid(current_sid) if current_sid else None
        if current_player:
            await sio.emit(
                ServerEvent.TURN_UPDATE,
                {"current_player": current_player.name, "timer": game.settings.turn_timer},
                to=sid,
            )
