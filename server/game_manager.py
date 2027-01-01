import json
import random
import string
import uuid
from collections import Counter
from pathlib import Path
from typing import Optional

from server.constants import (
    GAME_ID_LENGTH,
    ChatMessageType,
    GamePhase,
    Role,
    VoteType,
)
from server.models import ChatMessage, Game, GameSettings, Player


class GameManager:
    def __init__(self):
        self.games: dict[str, Game] = {}
        self.sid_to_game: dict[str, str] = {}
        self.word_pairs = self._load_word_pairs()

    def _load_word_pairs(self) -> list[dict]:
        path = Path(__file__).parent.parent / "data" / "word_pairs.json"
        with open(path) as f:
            data = json.load(f)
        return data["pairs"]

    def _generate_game_id(self) -> str:
        while True:
            game_id = "".join(
                random.choices(string.ascii_uppercase, k=GAME_ID_LENGTH)
            )
            if game_id not in self.games:
                return game_id

    def create_game(self, host_sid: str, host_name: str) -> Game:
        game_id = self._generate_game_id()
        token = uuid.uuid4().hex
        host = Player(sid=host_sid, name=host_name, token=token, is_host=True)
        game = Game(game_id=game_id, host_id=host_sid, players=[host])
        self.games[game_id] = game
        self.sid_to_game[host_sid] = game_id
        return game

    def join_game(
        self, game_id: str, sid: str, player_name: str
    ) -> tuple[Game, Player]:
        game = self.games.get(game_id.upper())
        if not game:
            raise ValueError("Game not found")
        if game.phase != GamePhase.LOBBY:
            raise ValueError("Game already in progress")
        for p in game.players:
            if p.name.lower() == player_name.lower():
                raise ValueError("Name already taken")
        token = uuid.uuid4().hex
        player = Player(sid=sid, name=player_name, token=token)
        game.players.append(player)
        self.sid_to_game[sid] = game_id.upper()
        self._add_system_message(game, f"{player_name} joined the game")
        return game, player

    def reconnect_player(
        self, game_id: str, sid: str, token: str
    ) -> tuple[Game, Player]:
        game = self.games.get(game_id.upper())
        if not game:
            raise ValueError("Game not found")
        player = game.get_player_by_token(token)
        if not player:
            raise ValueError("Invalid reconnection token")
        old_sid = player.sid
        self.sid_to_game.pop(old_sid, None)
        player.sid = sid
        player.is_connected = True
        self.sid_to_game[sid] = game_id.upper()
        if game.host_id == old_sid:
            game.host_id = sid
        if old_sid in game.votes:
            game.votes[sid] = game.votes.pop(old_sid)
        if old_sid in game.turn_order:
            game.turn_order = [sid if s == old_sid else s for s in game.turn_order]
        if old_sid in game.vote_order:
            game.vote_order = [sid if s == old_sid else s for s in game.vote_order]
        self._add_system_message(game, f"{player.name} reconnected")
        return game, player

    def disconnect_player(self, sid: str) -> Optional[tuple[Game, Player]]:
        game_id = self.sid_to_game.get(sid)
        if not game_id:
            return None
        game = self.games.get(game_id)
        if not game:
            return None
        player = game.get_player_by_sid(sid)
        if not player:
            return None
        player.is_connected = False
        self._add_system_message(game, f"{player.name} disconnected")
        return game, player

    def remove_player(self, game: Game, target_sid: str) -> Player:
        player = game.get_player_by_sid(target_sid)
        if not player:
            raise ValueError("Player not found")
        game.players.remove(player)
        self.sid_to_game.pop(target_sid, None)
        self._add_system_message(game, f"{player.name} was kicked")
        return player

    def update_settings(self, game: Game, settings: dict) -> GameSettings:
        if game.phase != GamePhase.LOBBY:
            raise ValueError("Cannot change settings after game starts")
        if "num_undercover" in settings:
            game.settings.num_undercover = int(settings["num_undercover"])
        if "num_mr_white" in settings:
            game.settings.num_mr_white = int(settings["num_mr_white"])
        if "vote_type" in settings:
            game.settings.vote_type = VoteType(settings["vote_type"])
        if "turn_timer" in settings:
            game.settings.turn_timer = (
                int(settings["turn_timer"]) if settings["turn_timer"] else None
            )
        if "discussion_timer" in settings:
            game.settings.discussion_timer = (
                int(settings["discussion_timer"])
                if settings["discussion_timer"]
                else None
            )
        return game.settings

    def start_game(self, game: Game) -> dict:
        total = len(game.players)
        needed = game.settings.num_undercover + game.settings.num_mr_white + 1
        if total < needed:
            raise ValueError(
                f"Need at least {needed} players "
                f"({game.settings.num_undercover} undercover + "
                f"{game.settings.num_mr_white} mr white + at least 1 civilian)"
            )

        pair = random.choice(self.word_pairs)
        game.word_pair = (pair["civilian"], pair["undercover"])

        roles = (
            [Role.UNDERCOVER] * game.settings.num_undercover
            + [Role.MR_WHITE] * game.settings.num_mr_white
            + [Role.CIVILIAN] * (total - game.settings.num_undercover - game.settings.num_mr_white)
        )
        random.shuffle(roles)

        for player, role in zip(game.players, roles):
            player.role = role
            if role == Role.CIVILIAN:
                player.word = pair["civilian"]
            elif role == Role.UNDERCOVER:
                player.word = pair["undercover"]
            else:
                player.word = None

        player_sids = [p.sid for p in game.players]
        random.shuffle(player_sids)
        game.turn_order = player_sids
        game.current_turn_index = 0
        game.current_round = 1
        game.phase = GamePhase.CLUE

        self._add_system_message(game, "Game started! Clue phase begins.")

        return {
            player.sid: {
                "role": player.role.value,
                "word": player.word,
                "turn_order": [
                    self._get_player_name(game, sid)
                    for sid in game.turn_order
                ],
            }
            for player in game.players
        }

    def get_current_turn_sid(self, game: Game) -> Optional[str]:
        if game.phase != GamePhase.CLUE:
            return None
        while game.current_turn_index < len(game.turn_order):
            sid = game.turn_order[game.current_turn_index]
            player = game.get_player_by_sid(sid)
            if player and player.is_alive:
                return sid
            game.current_turn_index += 1
        return None

    def submit_clue(self, game: Game, sid: str, clue: str) -> dict:
        if game.phase != GamePhase.CLUE:
            raise ValueError("Not in clue phase")
        current_sid = self.get_current_turn_sid(game)
        if sid != current_sid:
            raise ValueError("Not your turn")
        clue = clue.strip()
        if not clue:
            raise ValueError("Clue cannot be empty")

        player = game.get_player_by_sid(sid)
        entry = {
            "player_sid": sid,
            "player_name": player.name,
            "clue": clue,
            "round": game.current_round,
        }
        game.clue_history.append(entry)
        game.current_turn_index += 1

        next_sid = self.get_current_turn_sid(game)
        if next_sid is None:
            game.phase = GamePhase.DISCUSSION
            self._add_system_message(
                game, "All clues submitted. Discussion phase begins."
            )

        return entry

    def skip_turn(self, game: Game) -> Optional[dict]:
        current_sid = self.get_current_turn_sid(game)
        if not current_sid:
            return None
        player = game.get_player_by_sid(current_sid)
        entry = {
            "player_sid": current_sid,
            "player_name": player.name,
            "clue": "(skipped)",
            "round": game.current_round,
        }
        game.clue_history.append(entry)
        game.current_turn_index += 1

        next_sid = self.get_current_turn_sid(game)
        if next_sid is None:
            game.phase = GamePhase.DISCUSSION
            self._add_system_message(
                game, "All clues submitted. Discussion phase begins."
            )

        return entry

    def end_discussion(self, game: Game) -> None:
        if game.phase != GamePhase.DISCUSSION:
            raise ValueError("Not in discussion phase")
        game.phase = GamePhase.VOTING
        game.votes.clear()
        if game.settings.vote_type == VoteType.SEQUENTIAL:
            game.vote_order = [
                p.sid for p in game.players if p.is_alive
            ]
            game.current_vote_index = 0
        self._add_system_message(game, "Voting phase begins.")

    def cast_vote(
        self, game: Game, voter_sid: str, target_sid: str
    ) -> Optional[dict]:
        if game.phase != GamePhase.VOTING:
            raise ValueError("Not in voting phase")
        voter = game.get_player_by_sid(voter_sid)
        target = game.get_player_by_sid(target_sid)
        if not voter or not voter.is_alive:
            raise ValueError("You cannot vote")
        if not target or not target.is_alive:
            raise ValueError("Invalid vote target")
        if voter_sid == target_sid:
            raise ValueError("Cannot vote for yourself")

        if game.settings.vote_type == VoteType.SEQUENTIAL:
            expected = game.vote_order[game.current_vote_index]
            if voter_sid != expected:
                raise ValueError("Not your turn to vote")
            game.current_vote_index += 1

        game.votes[voter_sid] = target_sid

        alive_sids = game.get_alive_player_sids()
        if len(game.votes) >= len(alive_sids):
            return self._resolve_votes(game)

        return None

    def _resolve_votes(self, game: Game) -> dict:
        vote_counts = Counter(game.votes.values())
        max_votes = max(vote_counts.values())
        tied = [sid for sid, count in vote_counts.items() if count == max_votes]

        vote_detail = {
            self._get_player_name(game, voter): self._get_player_name(game, target)
            for voter, target in game.votes.items()
        }

        if len(tied) > 1:
            return {
                "tied": True,
                "tied_players": [
                    {"sid": sid, "name": self._get_player_name(game, sid)}
                    for sid in tied
                ],
                "votes": vote_detail,
                "eliminated": None,
            }

        eliminated_sid = tied[0]
        eliminated = game.get_player_by_sid(eliminated_sid)
        eliminated.is_alive = False

        result = {
            "tied": False,
            "votes": vote_detail,
            "eliminated": {
                "sid": eliminated_sid,
                "name": eliminated.name,
                "role": eliminated.role.value,
            },
        }

        self._add_system_message(
            game,
            f"{eliminated.name} was eliminated. "
            f"They were {eliminated.role.value.replace('_', ' ')}.",
        )

        if eliminated.role == Role.MR_WHITE:
            game.phase = GamePhase.MR_WHITE_GUESS
            result["mr_white_guess"] = True
        else:
            winner = self._check_win_condition(game)
            if winner:
                result["game_over"] = True
                result["winner"] = winner
                game.winner = winner
                game.phase = GamePhase.FINISHED
            else:
                self._start_new_round(game)

        return result

    def handle_mr_white_guess(self, game: Game, guess: str) -> dict:
        if game.phase != GamePhase.MR_WHITE_GUESS:
            raise ValueError("Not in Mr. White guess phase")
        guess = guess.strip()
        civilian_word = game.word_pair[0]
        correct = guess.lower() == civilian_word.lower()

        if correct:
            game.winner = "mr_white"
            game.phase = GamePhase.FINISHED
            self._add_system_message(
                game,
                f"Mr. White guessed '{guess}' — correct! Mr. White wins!",
            )
        else:
            self._add_system_message(
                game,
                f"Mr. White guessed '{guess}' — wrong!",
            )
            winner = self._check_win_condition(game)
            if winner:
                game.winner = winner
                game.phase = GamePhase.FINISHED
            else:
                self._start_new_round(game)

        return {
            "guess": guess,
            "correct": correct,
            "winner": game.winner,
        }

    def _check_win_condition(self, game: Game) -> Optional[str]:
        alive = game.get_alive_players()
        civilians = [p for p in alive if p.role == Role.CIVILIAN]
        undercovers = [p for p in alive if p.role == Role.UNDERCOVER]
        mr_whites = [p for p in alive if p.role == Role.MR_WHITE]

        if not undercovers and not mr_whites:
            self._add_system_message(game, "Civilians win!")
            return "civilians"

        if mr_whites and len(alive) <= 2:
            self._add_system_message(game, "Mr. White wins by survival!")
            return "mr_white"

        if undercovers and not mr_whites and len(undercovers) >= len(civilians):
            self._add_system_message(game, "Undercover wins!")
            return "undercover"

        return None

    def _start_new_round(self, game: Game) -> None:
        game.current_round += 1
        game.current_turn_index = 0
        game.votes.clear()
        game.current_vote_index = 0
        game.phase = GamePhase.CLUE
        self._add_system_message(
            game, f"Round {game.current_round} — Clue phase begins."
        )

    def add_chat_message(self, game: Game, sid: str, message: str) -> ChatMessage:
        player = game.get_player_by_sid(sid)
        if not player:
            raise ValueError("Player not found")
        message = message.strip()
        if not message:
            raise ValueError("Message cannot be empty")
        chat_msg = ChatMessage(
            id=uuid.uuid4().hex,
            player_name=player.name,
            message=message,
        )
        game.chat_history.append(chat_msg)
        return chat_msg

    def _add_system_message(self, game: Game, message: str) -> ChatMessage:
        chat_msg = ChatMessage(
            id=uuid.uuid4().hex,
            player_name="System",
            message=message,
            type=ChatMessageType.SYSTEM,
        )
        game.chat_history.append(chat_msg)
        return chat_msg

    def get_game_by_sid(self, sid: str) -> Optional[Game]:
        game_id = self.sid_to_game.get(sid)
        if game_id:
            return self.games.get(game_id)
        return None

    def get_game_over_data(self, game: Game) -> dict:
        return {
            "winner": game.winner,
            "word_pair": {
                "civilian": game.word_pair[0],
                "undercover": game.word_pair[1],
            },
            "players": [
                {
                    "name": p.name,
                    "role": p.role.value,
                    "word": p.word,
                    "is_alive": p.is_alive,
                }
                for p in game.players
            ],
            "clue_history": game.clue_history,
        }

    def reset_game(self, game: Game) -> None:
        for player in game.players:
            player.role = None
            player.word = None
            player.is_alive = True
        game.phase = GamePhase.LOBBY
        game.current_round = 0
        game.turn_order.clear()
        game.current_turn_index = 0
        game.word_pair = None
        game.clue_history.clear()
        game.votes.clear()
        game.vote_order.clear()
        game.current_vote_index = 0
        game.winner = None
        self._add_system_message(game, "Game reset. Waiting for host to start.")

    def _get_player_name(self, game: Game, sid: str) -> str:
        player = game.get_player_by_sid(sid)
        return player.name if player else "Unknown"

    def get_lobby_data(self, game: Game) -> dict:
        return {
            "game_id": game.game_id,
            "players": [
                {
                    "name": p.name,
                    "is_host": p.is_host,
                    "is_connected": p.is_connected,
                    "is_alive": p.is_alive,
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
        }
