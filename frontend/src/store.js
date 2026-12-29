import { create } from 'zustand';

const LOBBY_URL = 'ws://localhost:8000/ws/lobby';
const GAME_BASE = 'ws://localhost:8000/ws/game/';

export const useGame = create((set, get) => ({
  screen: 'lobby', socket: null, playerId: null, state: null,
  lobby: {players: [], target: 3}, error: '', busy: false,
  connectLobby: () => {
    const old = get().socket; if (old) old.close();
    const ws = new WebSocket(LOBBY_URL);
    ws.onmessage = e => {
      const msg = JSON.parse(e.data);
      if (msg.type === 'welcome') set({playerId: msg.player_id});
      if (msg.type === 'lobby') set({lobby: msg});
      if (msg.type === 'error') set({error: msg.message});
      if (msg.type === 'lobby' && msg.started && get().playerId) get().connectGame();
    };
    ws.onclose = () => {};
    set({socket: ws, error: ''});
  },
  join: (name, count) => {
    const ws = get().socket;
    if (ws?.readyState === WebSocket.OPEN) ws.send(JSON.stringify({action:'join', name, players_count:Number(count)}));
    else set({error:'Нет соединения с сервером.'});
  },
  connectGame: () => {
    if (get().screen === 'game') return;
    const id = get().playerId; if (!id) return;
    const ws = new WebSocket(GAME_BASE + id);
    ws.onmessage = e => {
      const msg = JSON.parse(e.data);
      if (msg.type === 'state') set({state:msg.state, screen:'game', error:''});
      if (msg.type === 'error') set({error:msg.message});
    };
    set({socket:ws});
  },
  send: payload => {
    const ws = get().socket;
    if (ws?.readyState === WebSocket.OPEN) { ws.send(JSON.stringify(payload)); set({error:''}); }
    else set({error:'Нет соединения с сервером.'});
  },
  clearError: () => set({error:''})
}));
