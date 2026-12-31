from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from server.constants import (
    ChatMessageType,
    GamePhase,
    Role,
    VoteType,
)


@dataclass
class Player:
    sid: str
    name: str
    token: str
    is_host: bool = False
    role: Optional[Role] = None
    word: Optional[str] = None
    is_alive: bool = True
    is_connected: bool = True


@dataclass
class ChatMessage:
    id: str
    player_name: str
    message: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    type: ChatMessageType = ChatMessageType.PLAYER


@dataclass
class GameSettings:
    num_undercover: int = 1
    num_mr_white: int = 1
    vote_type: VoteType = VoteType.SIMULTANEOUS
    turn_timer: Optional[int] = None
    discussion_timer: Optional[int] = None


@dataclass
class Game:
    game_id: str
    host_id: str
    settings: GameSettings = field(default_factory=GameSettings)
    players: list[Player] = field(default_factory=list)
    phase: GamePhase = GamePhase.LOBBY
    current_round: int = 0
    turn_order: list[str] = field(default_factory=list)
    current_turn_index: int = 0
    word_pair: Optional[tuple[str, str]] = None
    clue_history: list[dict] = field(default_factory=list)
    votes: dict[str, str] = field(default_factory=dict)
    vote_order: list[str] = field(default_factory=list)
    current_vote_index: int = 0
    chat_history: list[ChatMessage] = field(default_factory=list)
    winner: Optional[str] = None

    def get_player_by_sid(self, sid: str) -> Optional[Player]:
        for player in self.players:
            if player.sid == sid:
                return player
        return None

    def get_player_by_token(self, token: str) -> Optional[Player]:
        for player in self.players:
            if player.token == token:
                return player
        return None

    def get_player_by_name(self, name: str) -> Optional[Player]:
        for player in self.players:
            if player.name.lower() == name.lower():
                return player
        return None

    def get_alive_players(self) -> list[Player]:
        return [p for p in self.players if p.is_alive]

    def get_alive_player_sids(self) -> list[str]:
        return [p.sid for p in self.players if p.is_alive]
