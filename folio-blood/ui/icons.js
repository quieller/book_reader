const paths={
 library:'M4 4v16M8 4v16M12 8v12M15 4l5 16',
 stats:'M4 20V12M10 20V4M16 20V9M22 20V6',
 bookmark:'M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4Z',
 book:'M12 6Q6 3 2 5v14q4-2 10 1 6-3 10-1V5q-4-2-10 1v14',
 plus:'M12 5v14M5 12h14',minus:'M5 12h14',
 sun:'M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1 1M18 18l1 1M5 19l1-1M18 6l1-1',
 moon:'M20 15A9 9 0 0 1 9 3a9.1 9.1 0 1 0 11 12Z',
 arrow:'M4 12h16M14 6l6 6-6 6',next:'M9 6l6 6-6 6',back:'M15 6l-6 6 6 6',
 search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2',
 more:'M5 12h.1M12 12h.1M19 12h.1',
 mark:'M6 4q0-1 1-1h10q1 0 1 1v17l-6-4-6 4Z M10 10l2 2 3-4',
 fire:'M13 2c1 6-7 6-5 11-2 0-3-2-3-3-4 9 6 15 12 10 5-4 2-10 1-11 0 2-1 3-2 3 2-5-2-9-3-10Z',
 calendar:'M3 7q0-2 2-2h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2ZM3 10h18M7 3v4M17 3v4M8 14h1M13 14h1',
 close:'M6 6l12 12M18 6 6 18',panel:'M3 4h18v16H3zM9 4v16',
 fit:'M3 4v16M21 4v16M6 12h12M9 9l-3 3 3 3M15 9l3 3-3 3',
 settings:'M4 7h7M15 7h5M4 17h3M11 17h9M15 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M11 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
 trophy:'M7 4h10v6a5 5 0 1 1-10 0zM7 6H3q0 6 4 6M17 6h4q0 6-4 6M12 15v5M8 21h8',
 pages:'M5 3h10l4 4v14H5zM14 3v6h5M9 13h6M9 17h4',check:'M5 12l5 5 9-10'
}
const icon=n=>'<svg aria-hidden="true" viewBox="0 0 24 24"><path '+(n==='more'?'stroke-width="3.6" ':'')+'d="'+paths[n]+'"/></svg>'
const logo='<svg viewBox="0 0 36 36" aria-hidden="true" style="stroke:none"><path fill="currentColor" d="M2 7L15 11V32L2 27ZM18 11L32 6V26L18 32Z"/><path fill="var(--bg)" d="M24 8l5-2v13l-2-2-3 4z"/></svg>'
function landscape(){
 let s='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 720 260"><defs><linearGradient id="sky" x2="0" y2="1"><stop stop-color="#123536"/><stop offset=".62" stop-color="#658581"/><stop offset="1" stop-color="#f8bb77"/></linearGradient><linearGradient id="h"><stop stop-color="#122f30"/><stop offset=".45" stop-color="#122f30" stop-opacity=".95"/><stop offset="1" stop-color="#122f30" stop-opacity="0"/></linearGradient></defs><path fill="url(#sky)" d="M0 0h720v260H0z"/>'
 for(let i=0;i<152;i++)s+='<circle fill="#fff" opacity=".68" cx="'+(i*197%720)+'" cy="'+(i*i*67%170)+'" r="'+(i%6?.7:1.3)+'"/>'
 for(let r of [62,48,32])s+='<circle cx="601" cy="85" r="'+r+'" fill="#ffda98" opacity="'+(r===32?.95:.1)+'"/>'
 ;['7d9890','47746d','28514c','193d3d','0c2326'].forEach((c,i)=>{
  let p='M0 260 '
  for(let x=0;x<=720;x+=3){
   const y=Math.round(147+i*23+23*Math.sin(x/51+i)+10*Math.cos(x/22-i)+2*Math.sin(x/3)-Math.max(0,x-630)*.48)
   p+='L'+x+' '+y
   if(i>1&&x>370){let a=Math.round((2+Math.cos(x*47))*((x/720)**6)*14);p+='l2 -'+a+' 3 '+a}
  }
  s+='<path d="'+p+'V260Z" fill="#'+c+'"/>'
 })
 return 'data:image/svg+xml,'+encodeURIComponent(s+'<path fill="url(#h)" d="M0 0h720v260H0z"/></svg>')
}
const scene=landscape()
