from enum import Enum


class Role(str, Enum):
    CIVILIAN = "civilian"
    UNDERCOVER = "undercover"
    MR_WHITE = "mr_white"


class GamePhase(str, Enum):
    LOBBY = "lobby"
    CLUE = "clue"
    DISCUSSION = "discussion"
    VOTING = "voting"
    MR_WHITE_GUESS = "mr_white_guess"
    FINISHED = "finished"


class VoteType(str, Enum):
    SIMULTANEOUS = "simultaneous"
    SEQUENTIAL = "sequential"


class ChatMessageType(str, Enum):
    PLAYER = "player"
    SYSTEM = "system"


class ClientEvent:
    JOIN_GAME = "join_game"
    START_GAME = "start_game"
    SUBMIT_CLUE = "submit_clue"
    SEND_CHAT = "send_chat"
    CAST_VOTE = "cast_vote"
    END_DISCUSSION = "end_discussion"
    MR_WHITE_GUESS = "mr_white_guess"
    KICK_PLAYER = "kick_player"
    NEW_GAME = "new_game"


class ServerEvent:
    LOBBY_UPDATE = "lobby_update"
    GAME_START = "game_start"
    PHASE_CHANGE = "phase_change"
    TURN_UPDATE = "turn_update"
    CLUE_SUBMITTED = "clue_submitted"
    CHAT_MESSAGE = "chat_message"
    CHAT_HISTORY = "chat_history"
    VOTE_CAST = "vote_cast"
    VOTE_RESULT = "vote_result"
    MR_WHITE_PROMPT = "mr_white_prompt"
    MR_WHITE_RESULT = "mr_white_result"
    GAME_OVER = "game_over"
    PLAYER_DISCONNECTED = "player_disconnected"
    PLAYER_RECONNECTED = "player_reconnected"
    ERROR = "error"


GAME_ID_LENGTH = 4
MIN_PLAYERS = 3
MAX_PLAYERS = 20
DEFAULT_TURN_TIMER = 30
DEFAULT_DISCUSSION_TIMER = 120
