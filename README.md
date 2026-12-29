# UNO Online — 3–4 игрока

## Стек
- Backend: Python + FastAPI + WebSocket
- Frontend: React + Vite + Zustand
- Одна общая комната в памяти процесса (для локального запуска).

## Запуск backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## Запуск frontend
В другом терминале:
```bash
cd frontend
npm install
npm run dev
```
Открыть http://localhost:5173

## WebSocket
- `ws://localhost:8000/ws/lobby` — подключение к лобби, join/leave, список игроков.
- `ws://localhost:8000/ws/game/{player_id}` — игровое состояние и команды.

## Примечания
- Первый вошедший игрок выбирает количество участников: 3 или 4.
- Игра автоматически стартует, когда набрано выбранное число игроков.
- Сервер авторитетно хранит состояние; клиент получает только свою руку и общую информацию.
- Текущая версия хранит комнату в памяти, поэтому предназначена для локального запуска/прототипа. Для production нужны комнаты, переподключение, хранение сессий и синхронизация между worker-процессами.
