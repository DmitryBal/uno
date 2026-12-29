import React, {useEffect, useState} from 'react';
import {useGame} from './store';

const colors = ['red','blue','green','yellow'];
const colorNames = {red:'Красный', blue:'Синий', green:'Зелёный', yellow:'Жёлтый'};
const cardClass = c => {
  const color = c.split(':')[0];
  return `uno-card ${color === 'black' ? 'black' : color}`;
};
function CardFace({label, onClick, disabled=false, small=false}) {
  const face = label.split(':')[1];
  const text = ({skip:'⊘',reverse:'⇄','+2':'+2',wild:'✦','wild+4':'+4'})[face] ?? face;
  return <button disabled={disabled} onClick={onClick} className={`${cardClass(label)} ${small?'small':''}`}><span>{text}</span></button>;
}
export default function App() {
  const {screen, lobby, state, error, connectLobby, join, send, playerId} = useGame();
  const [name,setName] = useState('Игрок');
  const [count,setCount] = useState(3);
  const [chosen,setChosen] = useState('red');
  const [uno,setUno] = useState(false);
  useEffect(()=>{connectLobby();},[]);
  const myIndex = state?.players?.findIndex((_,i)=>i === state.current_player);
  const isMyTurn = state && state.players[state.current_player] && state.hand;
  const hand = state?.hand || [];
  const play = label => {
    const black = label.startsWith('black:');
    send({action:'play', card:label, ...(black?{color:chosen}:{}), uno});
    setUno(false);
  };
  if (screen !== 'game' || !state) return <main className="page"><header><div className="logo">UNO<span>ONLINE</span></div><div className="pill">3–4 игрока</div></header>
    <section className="lobby-panel"><div className="eyebrow">ОНЛАЙН-КОМНАТА</div><h1>Соберите компанию<br/>и начинайте игру</h1><p className="muted">Выберите количество участников и дождитесь остальных игроков.</p>
      <label>Ваше имя<input value={name} maxLength="20" onChange={e=>setName(e.target.value)} /></label>
      <label>Количество игроков<select value={count} onChange={e=>setCount(Number(e.target.value))}><option value="3">3 игрока</option><option value="4">4 игрока</option></select></label>
      <button className="primary" onClick={()=>join(name,count)}>Войти в комнату</button>
      <div className="room"><div className="room-head"><b>Игроки в комнате</b><span>{lobby.players?.length || 0}/{lobby.target || count}</span></div>
      {(lobby.players||[]).map((p,i)=><div className="player-row" key={p.id}><span className="avatar">{p.name.slice(0,1).toUpperCase()}</span>{p.name}{p.id===playerId?<em>Вы</em>:null}</div>)}
      {!lobby.players?.length && <p className="muted">Пока никого нет. Будьте первым!</p>}
      </div>
    </section>{error&&<div className="toast">{error}</div>}<footer>UNO · Играйте честно, побеждайте красиво</footer></main>;

  const currentName = state.players[state.current_player]?.name;
  return <main className="game-page"><header><div className="logo">UNO<span>ONLINE</span></div><div className="turn-pill">{state.your_turn ? 'Ваш ход' : `Ходит: ${currentName}`}</div></header>
    <section className="table">
      <div className="opponents">{state.players.map((p,i)=><div className={`opponent ${i===state.current_player?'active':''}`} key={p.name}><div className="avatar">{p.name.slice(0,1).toUpperCase()}</div><b>{p.name}</b><span>{p.cards_count} карт</span><small>{p.score} очков</small></div>)}</div>
      <div className="center-play"><div className="deck-back" onClick={()=>send({action:'draw'})}><span>UNO</span><small>ВЗЯТЬ КАРТУ</small></div>
        {state.top_card && <div className="discard"><CardFace label={state.top_card}/><small>СБРОС</small></div>}
      </div>
      <div className="status-line">Активный цвет: <b className={state.current_color}>{colorNames[state.current_color]}</b> · {state.direction==='clockwise'?'По часовой стрелке':'Против часовой стрелки'}</div>
    </section>
    <section className="hand-area"><div className="hand-title"><h2>Ваши карты</h2><span>{hand.length} карт</span></div><div className="hand">{hand.map((c,i)=><CardFace key={i} label={c} disabled={!state.legal_cards?.includes(c)} onClick={()=>play(c)}/>)}</div>
      <div className="actions"><button onClick={()=>send({action:'draw'})}>Взять карту</button><button onClick={()=>setUno(true)} className={uno?'selected':''}>Объявить UNO</button>
      {state.pending_draw_two&&<button onClick={()=>send({action:'resolve_draw_two'})}>Взять 2 карты</button>}
      {state.pending_wild_four&&<><button onClick={()=>send({action:'resolve_wild_four'})}>Принять +4</button><button onClick={()=>send({action:'resolve_wild_four',challenge:true})}>Оспорить +4</button></>}
      <select value={chosen} onChange={e=>setChosen(e.target.value)}>{colors.map(c=><option value={c} key={c}>{colorNames[c]}</option>)}</select></div>
    </section>
    {state.phase!=='playing'&&<div className="overlay"><div className="result"><h2>{state.phase==='game_over'?'Игра завершена':'Раунд завершён'}</h2><p>Победитель: {state.players[state.round_winner]?.name}</p>{state.phase==='round_over'&&<button className="primary" onClick={()=>send({action:'new_round'})}>Следующий раунд</button>}</div></div>}
    {error&&<div className="toast">{error}</div>}
  </main>;
}
