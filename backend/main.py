from __future__ import annotations
import asyncio
import uuid
from typing import Any
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from uno_game import UnoGame, Card, Color, Kind, IllegalAction

app = FastAPI(title="UNO WebSocket Server")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

lock = asyncio.Lock()
lobby: dict[str, Any] = {"players": {}, "target": 3, "started": False}
game: UnoGame | None = None
game_players: dict[str, int] = {}
lobby_sockets: set[WebSocket] = set()
game_sockets: dict[str, WebSocket] = {}

def lobby_payload():
    return {
        "type": "lobby",
        "target": lobby["target"],
        "started": lobby["started"],
        "players": [{"id": pid, "name": p["name"]} for pid, p in lobby["players"].items()],
    }

def card_from_label(label: str) -> Card:
    parts = label.split(":")
    if len(parts) != 2:
        raise ValueError("Некорректная карта")
    color_part, face = parts
    color = None if color_part == "black" else Color(color_part)
    if face.isdigit():
        return Card(color, Kind.NUMBER, int(face))
    kinds = {"skip": Kind.SKIP, "reverse": Kind.REVERSE, "+2": Kind.DRAW_TWO,
             "wild": Kind.WILD, "wild+4": Kind.WILD_DRAW_FOUR}
    if face not in kinds:
        raise ValueError("Неизвестный тип карты")
    return Card(color, kinds[face])

async def broadcast_lobby():
    payload = lobby_payload()
    dead = []
    for ws in list(lobby_sockets):
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        lobby_sockets.discard(ws)

async def send_game_states():
    if game is None:
        return
    for pid, ws in list(game_sockets.items()):
        idx = game_players.get(pid)
        if idx is None:
            continue
        try:
            await ws.send_json({"type": "state", "state": {**game.state(idx), "your_turn": idx == game.current_player}, "player_id": pid})
        except Exception:
            game_sockets.pop(pid, None)

async def start_game():
    global game
    players = list(lobby["players"].items())
    if len(players) != lobby["target"] or lobby["started"]:
        return
    game = UnoGame([p["name"] for _, p in players])
    game.start_round()
    game_players.clear()
    for idx, (pid, _) in enumerate(players):
        game_players[pid] = idx
    lobby["started"] = True
    await broadcast_lobby()
    await send_game_states()

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.websocket("/ws/lobby")
async def lobby_ws(ws: WebSocket):
    await ws.accept()
    lobby_sockets.add(ws)
    player_id = str(uuid.uuid4())
    joined = False
    await ws.send_json({"type": "welcome", "player_id": player_id})
    await ws.send_json(lobby_payload())
    try:
        while True:
            msg = await ws.receive_json()
            async with lock:
                action = msg.get("action")
                if action == "join":
                    if lobby["started"]:
                        await ws.send_json({"type": "error", "message": "Игра уже началась."})
                        continue
                    name = str(msg.get("name", "")).strip()[:20]
                    target = int(msg.get("players_count", 3))
                    if target not in (3, 4):
                        await ws.send_json({"type": "error", "message": "Можно выбрать 3 или 4 игроков."})
                        continue
                    if not name:
                        await ws.send_json({"type": "error", "message": "Введите имя."})
                        continue
                    if joined:
                        lobby["players"][player_id]["name"] = name
                    else:
                        if lobby["players"] and lobby["target"] != target:
                            await ws.send_json({"type": "error", "message": "Количество игроков уже выбрал первый участник."})
                            continue
                        lobby["target"] = target
                        lobby["players"][player_id] = {"name": name}
                        joined = True
                    await broadcast_lobby()
                    await start_game()
                elif action == "leave":
                    lobby["players"].pop(player_id, None)
                    joined = False
                    await broadcast_lobby()
    except WebSocketDisconnect:
        async with lock:
            lobby_sockets.discard(ws)
            if joined and not lobby["started"]:
                lobby["players"].pop(player_id, None)
                await broadcast_lobby()

@app.websocket("/ws/game/{player_id}")
async def game_ws(ws: WebSocket, player_id: str):
    await ws.accept()
    if player_id not in game_players or game is None:
        await ws.send_json({"type": "error", "message": "Игрок не найден или игра ещё не началась."})
        await ws.close()
        return
    game_sockets[player_id] = ws
    async with lock:
        await ws.send_json({"type": "state", "state": game.state(game_players[player_id]), "player_id": player_id})
    try:
        while True:
            msg = await ws.receive_json()
            async with lock:
                idx = game_players[player_id]
                action = msg.get("action")
                try:
                    if action == "play":
                        card = card_from_label(msg["card"])
                        chosen = msg.get("color")
                        game.play(idx, card, chosen_color=chosen, announce_uno=bool(msg.get("uno", False)))
                    elif action == "draw":
                        game.draw(idx, play_if_possible=bool(msg.get("play_if_possible", True)))
                    elif action == "resolve_draw_two":
                        counter = card_from_label(msg["card"]) if msg.get("card") else None
                        game.resolve_draw_two(idx, counter_card=counter)
                    elif action == "resolve_wild_four":
                        game.resolve_wild_four(idx, challenge=bool(msg.get("challenge", False)))
                    elif action == "call_uno":
                        game.call_uno(idx)
                    elif action == "catch_uno":
                        game.catch_uno(idx, int(msg["accused_player"]))
                    elif action == "new_round":
                        if game.phase.value not in ("round_over",):
                            raise IllegalAction("Раунд ещё не завершён.")
                        game.start_round()
                    else:
                        raise IllegalAction("Неизвестное действие.")
                    await send_game_states()
                except (IllegalAction, ValueError, KeyError) as exc:
                    await ws.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        game_sockets.pop(player_id, None)
