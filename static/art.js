const paths={
 forge:'M2 7 12 1l10 6-10 6zM2 12l10 6 10-6M2 17l10 6 10-6',
 moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
 sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
 plus:'M5 12h14M12 5v14', close:'M5 5l14 14M5 19 19 5',
 bell:'M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3zM10 21h4',
 save:'M5 4a1 1 0 0 1 1-1h12a1 1 0 0 1 1 1v17l-7-5-7 5z',
 up:'M5 14l7-7 7 7M12 7v13',down:'M5 10l7 7 7-7M12 4v13',
 chat:'M21 11a9 8 0 1 1-17 4l-1 5 5-2M3 11a9 8 0 0 1 18 0',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0M15 15l6 6',
 back:'M20 12H4l7-7M4 12l7 7',
 branch:'M5 4v14c0 4 5 4 5 0s-5-4-5 0M5 13c10 0 13-3 13-9m-3 3 3-3 3 3',
 spark:'M10 3C9 10 8 11 2 13c6 1 7 3 8 9 2-6 3-8 9-9-6-2-7-3-9-10ZM19 2v6M16 5h6'
}
export const icon=n=>`<svg aria-hidden="true" viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"><path d="${paths[n]}"/></svg>`
const repeat=(n,fn)=>Array.from({length:n},(_,j)=>fn(j)).join('')
// Small vector landscapes, drawn in a shared 400 × 150 coordinate system.
export function art(n,id){
 const hill=(color,d)=>`<path fill="#${color}" d="${d}V170H-10Z"/>`
 const trees=(x,y,k)=>`<g transform="translate(${x} ${y}) scale(${k})"><path fill="#163e38" d="M-2 0v-13h-10L0-52l12 39H2V0z"/></g>`
 const sun=(x,y,r)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="#ffefab"/>`
 const roof=(x,y,h,c)=>`<g transform="translate(${x} ${y})"><path fill="#${c}" d="M0 0v-${h}l38-29 38 29v${h}Z"/><path fill="#ffffff77" d="M0 0v-${h}l38-29V0Z"/><path fill="#274650" d="M25 0v-37h25V0Z"/></g>`
 const scenes=[
 sun(253,57,37)+hill('82b9a3','M-10 75 43 43 89 70 151 33 271 105 360 45 415 65')+
 hill('498e7c','M-10 90Q58 31 184 89T420 69')+hill('a6c96f','M-10 121Q62 52 220 99T420 90')+
 '<path d="M204 95Q119 103 207 115T189 165" fill="none" stroke="#fff2bf" stroke-width="12"/>'+
 hill('235e51','M-10 100Q95 104 141 160H240Q325 102 420 100')+
 [[53,127,1.7],[78,133,1],[121,111,.9],[305,119,1.45],[333,124,2],[353,125,1.1]].map(a=>trees(...a)).join(''),
 repeat(13,j=>`<circle cx="203" cy="76" r="${57+j*11}" stroke="#fff" stroke-width="1" opacity=".4" fill="none"/>`)+
 '<path d="M-10 83H73L88 57 103 103 119 76H280L296 100 311 46 328 81H410" fill="none" stroke="#fff7d8" stroke-width="4"/>'+
 '<path fill="#a93f38" d="M180 29h44l14 12v24h24v43h-26v25h-43l-13-12v-24h-24l-12-12V53h36Z"/><path fill="#fffae8" d="M180 29h44v26h26v42h-26v25h-44V97h-26V55h26Z"/>',
 sun(111,45,20)+'<g transform="rotate(-18 200 75)"><circle cx="200" cy="75" r="54" fill="#594cad"/><path d="M148 57q45 12 102 0M148 93q40 12 102 0" fill="none" stroke="#9987ec" stroke-width="10"/><ellipse cx="200" cy="75" rx="110" ry="17" fill="none" stroke="#fff3d3" stroke-width="5"/><path d="M146 74a54 54 0 0 1 108 0" fill="#7566cf"/></g>'+sun(300,111,10),
 repeat(9,j=>`<path d="M-10 ${j*20-30}l420 126M410 ${j*20-30}L-10 ${j*20+96}" stroke="#fff" opacity=".35"/>`)+
 ['174472','2976b8','ebfffc'].map((c,j)=>`<path transform="translate(0 ${49-j*20})" fill="#${c}" d="m200 12 88 36-88 36-88-36Z"/>`).join('')+'<circle cx="200" cy="47" r="12" fill="#409eb5"/>',
 sun(128,56,43)+roof(62,151,53,'d07348')+roof(262,158,65,'d07348')+roof(162,136,79,'11695b')+hill('255753','M-10 122Q183 155 420 117')+trees(132,145,1.4)+trees(288,148,1.7),
 repeat(30,j=>`<path d="M-5 ${j*6-15}q100 65 200 0t220 0" fill="none" stroke="#4a9389" stroke-width="2"/>`)+sun(196,73,39)
 ]
 return `<svg viewBox="0 0 400 150" preserveAspectRatio="xMidYMid slice" aria-hidden="true">${n===0&&id%2===0?scenes[5]:scenes[n]}</svg>`
}
