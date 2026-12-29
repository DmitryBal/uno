"""
UNO для 3–4 игроков.

Реализация основных правил из приложенного PDF:
- 108 карт, по 7 карт каждому;
- совпадение по цвету, значению или символу;
- пропуск хода, смена направления, +2, смена цвета, смена цвета +4;
- UNO и штраф +2 за несвоевременное объявление;
- проверка законности +4;
- правило «вмешательство» для точной такой же карты «Пропусти ход»;
- цепочка +2: карты не суммируются, последний игрок берёт только 2 карты.

Модуль не содержит интерфейса: его можно подключить к существующему серверу/UI.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import random
from typing import Optional, Sequence


class Color(str, Enum):
    RED = "red"
    BLUE = "blue"
    GREEN = "green"
    YELLOW = "yellow"


class Kind(str, Enum):
    NUMBER = "number"
    SKIP = "skip"
    REVERSE = "reverse"
    DRAW_TWO = "draw_two"
    WILD = "wild"
    WILD_DRAW_FOUR = "wild_draw_four"


@dataclass(frozen=True)
class Card:
    color: Optional[Color]
    kind: Kind
    value: Optional[int] = None

    @property
    def label(self) -> str:
        if self.kind == Kind.NUMBER:
            return f"{self.color.value}:{self.value}"
        names = {
            Kind.SKIP: "skip",
            Kind.REVERSE: "reverse",
            Kind.DRAW_TWO: "+2",
            Kind.WILD: "wild",
            Kind.WILD_DRAW_FOUR: "wild+4",
        }
        return f"{self.color.value if self.color else 'black'}:{names[self.kind]}"


class Phase(str, Enum):
    READY = "ready"
    PLAYING = "playing"
    ROUND_OVER = "round_over"
    GAME_OVER = "game_over"


class IllegalAction(ValueError):
    pass


@dataclass
class Player:
    name: str
    hand: list[Card] = field(default_factory=list)
    score: int = 0


class UnoGame:
    """Игровой движок UNO. Все действия выполняются от имени текущего игрока."""

    def __init__(
        self,
        player_names: Sequence[str] = ("Игрок 1", "Игрок 2", "Игрок 3"),
        *,
        target_score: int = 500,
        rng: Optional[random.Random] = None,
    ):
        if len(player_names) not in (3, 4):
            raise ValueError("В UNO можно играть только втроём или вчетвером.")
        if target_score <= 0:
            raise ValueError("target_score должен быть положительным.")
        self.players = [Player(n) for n in player_names]
        self.num_players = len(self.players)
        self.target_score = target_score
        self.rng = rng or random.Random()
        self.phase = Phase.READY
        self.draw_pile: list[Card] = []
        self.discard_pile: list[Card] = []
        self.current_player = 0
        self.direction = 1
        self.current_color: Optional[Color] = None
        self.pending_draw_two = False
        self.pending_wild_four: Optional[dict] = None
        self.must_announce_uno: set[int] = set()
        self.round_winner: Optional[int] = None
        self.last_action: Optional[str] = None
        self.round_number = 0

    @staticmethod
    def make_deck() -> list[Card]:
        deck: list[Card] = []
        for color in Color:
            deck.append(Card(color, Kind.NUMBER, 0))
            for number in range(1, 10):
                deck.extend([Card(color, Kind.NUMBER, number)] * 2)
            for kind in (Kind.SKIP, Kind.REVERSE, Kind.DRAW_TWO):
                deck.extend([Card(color, kind)] * 2)
        deck.extend([Card(None, Kind.WILD) for _ in range(4)])
        deck.extend([Card(None, Kind.WILD_DRAW_FOUR) for _ in range(4)])
        return deck

    def start_round(self) -> None:
        if self.phase not in (Phase.READY, Phase.ROUND_OVER):
            raise IllegalAction("Нельзя начать новый раунд во время текущего.")
        self.round_number += 1
        self.draw_pile = self.make_deck()
        self.rng.shuffle(self.draw_pile)
        self.discard_pile = []
        self.direction = 1
        self.pending_draw_two = False
        self.pending_wild_four = None
        self.must_announce_uno.clear()
        self.round_winner = None
        for player in self.players:
            player.hand = [self._draw_one() for _ in range(7)]

        # Первая карта сброса должна быть числовой: активные эффекты не запускаются.
        while True:
            first = self._draw_one()
            if first.kind == Kind.NUMBER:
                self.discard_pile.append(first)
                self.current_color = first.color
                break
            self.draw_pile.insert(0, first)
            self.rng.shuffle(self.draw_pile)

        self.current_player = 0
        self.phase = Phase.PLAYING
        self.last_action = f"Раунд {self.round_number} начат."

    @property
    def top_card(self) -> Card:
        if not self.discard_pile:
            raise IllegalAction("Стопка сброса пуста.")
        return self.discard_pile[-1]

    def _draw_one(self) -> Card:
        if not self.draw_pile:
            if len(self.discard_pile) <= 1:
                raise IllegalAction("В колоде закончились карты.")
            top = self.discard_pile[-1]
            self.draw_pile = self.discard_pile[:-1]
            self.discard_pile = [top]
            self.rng.shuffle(self.draw_pile)
        return self.draw_pile.pop()

    def draw_cards(self, player_id: int, count: int) -> list[Card]:
        self._check_turn(player_id)
        if count < 0:
            raise IllegalAction("Количество карт не может быть отрицательным.")
        cards = [self._draw_one() for _ in range(count)]
        self.players[player_id].hand.extend(cards)
        return cards

    def _check_turn(self, player_id: int) -> None:
        if self.phase != Phase.PLAYING:
            raise IllegalAction("Сейчас раунд не идёт.")
        if player_id != self.current_player:
            raise IllegalAction("Сейчас ход другого игрока.")

    def _next(self, player_id: int, steps: int = 1) -> int:
        return (player_id + self.direction * steps) % self.num_players

    def _advance(self, steps: int = 1) -> None:
        self.current_player = self._next(self.current_player, steps)

    def can_play(self, card: Card) -> bool:
        if card not in self.players[self.current_player].hand:
            return False
        if card.kind in (Kind.WILD, Kind.WILD_DRAW_FOUR):
            return True
        return card.color == self.current_color or (
            card.kind == self.top_card.kind
            and (card.kind != Kind.NUMBER or card.value == self.top_card.value)
        )

    def legal_cards(self, player_id: Optional[int] = None) -> list[Card]:
        pid = self.current_player if player_id is None else player_id
        if not 0 <= pid < self.num_players:
            raise IllegalAction("Неизвестный игрок.")
        if pid != self.current_player or self.phase != Phase.PLAYING:
            return []
        return [c for c in self.players[pid].hand if self.can_play(c)]

    def play(
        self,
        player_id: int,
        card: Card,
        *,
        chosen_color: Optional[Color | str] = None,
        announce_uno: bool = False,
    ) -> dict:
        self._check_turn(player_id)
        hand = self.players[player_id].hand
        if card not in hand:
            raise IllegalAction("Такой карты нет на руке.")
        if not self.can_play(card):
            raise IllegalAction("Карту нельзя положить: не совпадает цвет, значение или символ.")

        if card.kind in (Kind.WILD, Kind.WILD_DRAW_FOUR):
            if chosen_color is None:
                raise IllegalAction("Для чёрной карты нужно выбрать цвет.")
            chosen_color = Color(chosen_color)
        elif chosen_color is not None:
            raise IllegalAction("Цвет можно выбирать только для чёрной карты.")

        if card.kind == Kind.WILD_DRAW_FOUR:
            # +4 разрешена, только если в руке нет карты текущего цвета.
            if any(c.color == self.current_color for c in hand if c != card):
                raise IllegalAction("+4 нельзя играть, если на руке есть карта текущего цвета.")

        # Предупреждение о забытом UNO можно поймать только до действия
        # следующего игрока. После начала его действия старое нарушение сгорает.
        expired_uno = set(self.must_announce_uno)
        self.must_announce_uno.difference_update(expired_uno)
        previous_color = self.current_color
        if card.kind == Kind.WILD_DRAW_FOUR:
            self._last_wild_four_hand = list(hand)
        hand.remove(card)
        self.discard_pile.append(card)
        self.current_color = chosen_color if card.kind in (Kind.WILD, Kind.WILD_DRAW_FOUR) else card.color
        self.last_action = f"{self.players[player_id].name} положил {card.label}"

        if len(hand) == 1:
            if announce_uno:
                self.must_announce_uno.discard(player_id)
            else:
                self.must_announce_uno.add(player_id)
        else:
            self.must_announce_uno.discard(player_id)

        if not hand:
            self._finish_round(player_id)
            return {"round_over": True, "winner": player_id}

        if card.kind == Kind.REVERSE:
            self.direction *= -1
            self._advance()
        elif card.kind == Kind.SKIP:
            self._advance(2)
        elif card.kind == Kind.DRAW_TWO:
            # По PDF +2 может быть отбита другой +2 любого цвета.
            self.pending_draw_two = True
            self._advance()
        elif card.kind == Kind.WILD_DRAW_FOUR:
            self.pending_wild_four = {
                "player": player_id,
                "previous_color": previous_color,
                "chosen_color": self.current_color,
            }
            self._advance()
        else:
            self._advance()

        return {"round_over": False, "next_player": self.current_player,
                "current_color": self.current_color.value}

    def draw(self, player_id: int, *, play_if_possible: bool = True) -> Optional[Card]:
        """Взять одну карту; если она подходит, её можно сразу сыграть."""
        self._check_turn(player_id)
        if self.pending_draw_two or self.pending_wild_four:
            raise IllegalAction("Сначала нужно разрешить действие штрафной карты.")
        self.must_announce_uno.clear()
        card = self._draw_one()
        self.players[player_id].hand.append(card)
        if play_if_possible and self.can_play(card):
            return card
        self._advance()
        return None

    def resolve_draw_two(self, player_id: int, *, counter_card: Optional[Card] = None) -> None:
        """Ответ на +2: можно отбиться +2 любого цвета, иначе взять 2 и пропустить."""
        self._check_turn(player_id)
        if not self.pending_draw_two:
            raise IllegalAction("Нет ожидающего действия +2.")
        if counter_card is not None:
            if counter_card not in self.players[player_id].hand or counter_card.kind != Kind.DRAW_TWO:
                raise IllegalAction("Отбиться можно только картой +2.")
            self.pending_draw_two = False
            self.play(player_id, counter_card)
            return
        self.players[player_id].hand.extend([self._draw_one(), self._draw_one()])
        self.pending_draw_two = False
        self._advance()

    def resolve_wild_four(
        self, player_id: int, *, challenge: bool = False
    ) -> dict:
        """Принять +4 или оспорить её. Успешное оспаривание штрафует сыгравшего."""
        self._check_turn(player_id)
        if not self.pending_wild_four:
            raise IllegalAction("Нет ожидающего действия +4.")
        data = self.pending_wild_four
        offender = data["player"]
        if challenge:
            # Проверяем руку сыгравшего до выкладывания +4.
            # Снимок сохраняется в поле _last_wild_four_hand.
            had_color = any(c.color == data["previous_color"]
                            for c in getattr(self, "_last_wild_four_hand", []))
            self.pending_wild_four = None
            if had_color:
                self.players[offender].hand.extend(self._draw_one() for _ in range(4))
                self.current_player = offender
                return {"challenge": "successful", "penalty_player": offender, "cards": 4}
            self.players[player_id].hand.extend(self._draw_one() for _ in range(6))
            self._advance()
            return {"challenge": "failed", "penalty_player": player_id, "cards": 6}
        self.players[player_id].hand.extend(self._draw_one() for _ in range(4))
        self.pending_wild_four = None
        self._advance()
        return {"challenge": "not_challenged", "penalty_player": player_id, "cards": 4}

    def intervene(self, player_id: int, card: Card) -> None:
        """Домашнее правило «вмешательство»: точная такая же карта «Пропусти ход»."""
        if self.phase != Phase.PLAYING:
            raise IllegalAction("Раунд не идёт.")
        if card.kind != Kind.SKIP or card != self.top_card:
            raise IllegalAction("Вмешательство возможно только идентичной картой «Пропусти ход».")
        if card not in self.players[player_id].hand:
            raise IllegalAction("Карты нет на руке.")
        self.current_player = player_id
        self.play(player_id, card)

    def call_uno(self, player_id: int) -> None:
        if player_id not in self.must_announce_uno:
            raise IllegalAction("Игрок не обязан объявлять UNO.")
        self.must_announce_uno.remove(player_id)

    def catch_uno(self, player_id: int, accused_player: int) -> None:
        """Поймать игрока, забывшего UNO, до начала его следующего хода."""
        self._check_turn(player_id)
        if accused_player not in self.must_announce_uno:
            raise IllegalAction("Нарушение UNO не зафиксировано или уже поздно.")
        self.players[accused_player].hand.extend([self._draw_one(), self._draw_one()])
        self.must_announce_uno.remove(accused_player)

    def _finish_round(self, winner: int) -> None:
        self.round_winner = winner
        points = sum(self.card_points(c) for i, p in enumerate(self.players)
                     if i != winner for c in p.hand)
        self.players[winner].score += points
        self.phase = Phase.GAME_OVER if self.players[winner].score >= self.target_score else Phase.ROUND_OVER
        self.last_action = f"{self.players[winner].name} выиграл раунд и получил {points} очков."

    @staticmethod
    def card_points(card: Card) -> int:
        if card.kind == Kind.NUMBER:
            return int(card.value or 0)
        if card.kind in (Kind.SKIP, Kind.REVERSE, Kind.DRAW_TWO):
            return 20
        return 50

    def state(self, player_id: Optional[int] = None) -> dict:
        """Публичное состояние. Рука показывается только запрошенному игроку."""
        result = {
            "phase": self.phase.value,
            "players": [{"name": p.name, "cards_count": len(p.hand), "score": p.score}
                        for p in self.players],
            "current_player": self.current_player,
            "direction": "clockwise" if self.direction == 1 else "counterclockwise",
            "top_card": self.top_card.label if self.discard_pile else None,
            "current_color": self.current_color.value if self.current_color else None,
            "draw_pile_count": len(self.draw_pile),
            "pending_draw_two": self.pending_draw_two,
            "pending_wild_four": self.pending_wild_four is not None,
            "round_winner": self.round_winner,
            "last_action": self.last_action,
        }
        if player_id is not None:
            if not 0 <= player_id < self.num_players:
                raise IllegalAction("Неизвестный игрок.")
            result["hand"] = [c.label for c in self.players[player_id].hand]
            result["legal_cards"] = [c.label for c in self.legal_cards(player_id)]
        return result

    def snapshot(self) -> dict:
        """Полный снимок для сохранения игры на сервере."""
        return {
            "players": [{"name": p.name, "hand": [c.label for c in p.hand], "score": p.score}
                        for p in self.players],
            "draw_pile": [c.label for c in self.draw_pile],
            "discard_pile": [c.label for c in self.discard_pile],
            "current_player": self.current_player,
            "direction": self.direction,
            "current_color": self.current_color.value if self.current_color else None,
            "phase": self.phase.value,
            "pending_draw_two": self.pending_draw_two,
            "pending_wild_four": self.pending_wild_four,
            "must_announce_uno": list(self.must_announce_uno),
            "round_winner": self.round_winner,
            "target_score": self.target_score,
            "round_number": self.round_number,
        }
