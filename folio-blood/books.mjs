// Small original, removable reading samples. The covers are PDF vector artwork.
export const titles = [
 ["The Night Sky","Book","171337","e1d6ff",[
  ["First light","Begin before the stars arrive. Find a place with a clear western horizon and watch the color drain from the sky. Bright points appear first. Pick one and sketch its location against a roof or a branch.","Return half an hour later. The point has moved relative to the branch, and a whole pattern has emerged around it. The first skill of an observer is simply to wait."],
  ["A clock overhead","The earth turns once relative to the stars in just under a day. In an hour the sky appears to turn about fifteen degrees around the celestial pole.","Stretch out an arm. A closed fist covers roughly ten degrees. Use it to estimate a gap between two stars and compare that gap to the distance each travels in an hour."],
  ["The quiet moon","At the boundary between lunar day and night, sunlight hits the surface at a low angle. A modest ridge casts a long shadow. With binoculars the roughness of the moon becomes startlingly clear.","Draw the edge of the light. Come back tomorrow and look for the shapes you recorded. A crater that stood out last night may already look almost flat."],
  ["A night notebook","Write down the time, the direction you faced and the weather. Give the sky a page of its own. Dots of different sizes can stand for stars of different brightness.","Leave room for questions. Which points seemed steady? Where was the moon? The notes acquire their value on the next clear evening, when you have something to compare."]]],
 ["Form & Space","Module","ef643b","241d19",[
  ["The space between","Draw a solid rectangle on a blank sheet. Move it from the center toward a corner. The shape remains the same, yet one version feels settled and the other seems to lean.","The margins are doing some of the work. Look at the space left on each side as four new shapes. Which has the most visual weight?"],
  ["Building a rhythm","Make a row of black squares with equal gaps. Double one gap. That pause divides a uniform row into two groups without adding a line or changing the squares.","Try the same exercise with words. Set a heading closer to the paragraph below it than to the one above it. Spacing alone can tell the reader which ideas belong together."],
  ["A study in scale","Choose a word, a number and a short sentence. Set each in the same typeface. Create three layouts that give priority to a different element each time.","Stand back and squint at the page. Notice which shapes survive. If the intended entry point disappears, change its size before adding a new color."]]],
 ["The Secret Forest","Book","103f37","e7edbb",[
  ["Under the canopy","From a distance the forest looks like a single roof. Walk beneath it and the roof breaks into layers. Each gap admits a different amount of light, and each layer has its own weather.","Find a patch of sun on the ground. Wait for the wind to move a high branch. For a few seconds, a new opening reaches the forest floor."],
  ["Reading the floor","The top layer of fallen leaves is a calendar. A few bright ones have just arrived. Beneath them, darker leaves are turning brittle, their fine veins easier to see.","Look for the places where insects have cut windows into a leaf. A tiny opening can show you the outline of a meal."],
  ["The fallen trunk","A log holds moisture long after the path beside it dries. Moss settles along the upper surface and seedlings sometimes take root in the softened wood.","Sketch the length of a fallen tree. Mark every change of texture and color. In a single drawing you can record many stages of decay and growth."]]],
 ["Orbital Mechanics","Module","e9dec4","202931",[
  ["Falling around Earth","Imagine throwing a ball from very high above a planet with no atmosphere. With more sideways speed, the ball travels farther before it meets the ground.","At the right speed, the surface curves away as quickly as the ball falls. Gravity still acts at every instant. The path is now an orbit."],
  ["Two distances","On an elliptical orbit the nearest point to Earth is called perigee and the farthest point is apogee. Earth lies at one focus of the ellipse.","Draw an ellipse with two pins and a loop of string. Keep the loop taut with a pencil. Move the pins closer and observe how the shape approaches a circle."],
  ["A change of pace","A satellite in an elliptical orbit moves fastest near perigee. As it climbs toward apogee, it trades kinetic energy for potential energy.","Mark equal intervals of time on a diagram. The marks spread apart near the planet and crowd together farther away."]]],
 ["Deep Water","Book","113376","ddf4ff",[
  ["A moving surface","Stand above the tide line and follow a fleck of foam. A crest carries it upward, then the fleck slips down the back. The next crest passes through the same spot.","Much of the motion you see is energy traveling across the surface. The water itself can trace small loops as the wave passes."],
  ["A changing palette","Sunlight entering the sea loses its warm colors quickly. Red light is absorbed near the surface, while blue light can reach farther through clear water.","An object that looks almost black at depth may turn brilliant red under a lamp. Its color was waiting for the right light."],
  ["Where light ends","Far below the reach of sunlight, small flashes mark the paths of animals. A light can lure a meal, signal a mate or startle a predator.","Imagine mapping this water with only the brief signals you can see. Long stretches of the page would remain empty."]]]
]
export function pdf(index){
 const [title,kind,bg,fg,chapters]=titles[index]
 const rgb=h=>h.match(/../g).map(n=>(parseInt(n,16)/255).toFixed(3)).join(' ')
 let s='',pages=[]
 const rect=(x,y,w,h,c)=>s+=rgb(c)+' rg '+[x,y,w,h].join(' ')+' re f\n'
 const label=(x,y,font,size,t,c)=>s+=rgb(c)+' rg BT /F'+font+' '+size+' Tf '+x+' '+y+' Td ('+t.replace(/[\\()]/g,'\\$&')+') Tj ET\n'
 function oval(x,y,w,h,c,stroke=false,rot=0){
  const a=Math.cos(rot),b=Math.sin(rot)
  s+='q '+[a,b,-b,a,x,y].map(n=>n.toFixed(3)).join(' ')+' cm '+rgb(c)+(stroke?' RG ':' rg ')
  for(let j=0;j<=80;j++){let t=j*Math.PI/40;s+=(w*Math.cos(t)).toFixed(2)+' '+(h*Math.sin(t)).toFixed(2)+(j?' l ':' m ')}
  s+=stroke?'S Q\n':'f Q\n'
 }
 function landscape(y,amp,c,f){s+=rgb(c)+' rg 0 0 m ';for(let x=0;x<=400;x+=2)s+=x+' '+Math.round(y+amp*(Math.sin(x/59+f)+.33*Math.sin(x/18+f)+.08*Math.cos(x/3)))+' l ';s+='400 0 l f\n'}
 rect(0,0,400,560,bg)
 if(!index){
  for(let i=0;i<145;i++)oval((i*439)%400,(i*i*71%518),i%7?0.8:1.7,1,'ffffff')
  for(let j=4;j>=0;j--)oval(211,224,72+j*14,72+j*14,['fff1d3','a087e6','745cc2','503795','362868'][j])
  for(let j=0;j<4;j++)landscape(152-j*37,36,['876cce','5746aa','302260','15112b'][j],j*3)
 }else if(index===1){
  for(let j=0;j<6;j++){let x=25+j%3*117,y=54+118*Math.floor(j/3);rect(x,y,117,118,['201f1d','f2dfbd','eb643a'][j%3]);oval(x+58,y+59,58,58,['ef643b','201f1d','f2dfbd','f2dfbd','ef643b','201f1d'][j])}
 }else if(index===2){
  oval(195,202,106,106,'e7bc60')
  for(let i=0;i<9;i++)for(let j=0;j<7;j++){let x=i*52-15,y=10+j*31+Math.sin(i*1.6)*73;oval(x,y,16,58,['408060','1b5d49','0c3329','7eaa69'][(i+j)%4],false,(j%2?1:-1)*.65)}
 }else if(index===3){
  oval(196,185,72,72,'e95532')
  for(let j=0;j<13;j++)oval(196,185,190,35+j*5,fg,true,-j*.09)
  oval(326,275,23,23,fg)
 }else for(let i=0;i<19;i++)landscape(250-i*15,27,['619fff','3270cc','1c55ad','0f428a','072962'][Math.floor(i/4)],i*.16)
 label(26,518,2,12,'F O L I O    /    0'+(index+1),fg)
 title.split(' ').reduce((y,w,i)=>{if(index===0||index===2){if(i===0)return y;w=i===1?'The '+w:w}if(index===1){if(i===1)return y;w=i===0?'Form &':w}label(24,y,index===1||index===3?2:3,index===3?51:62,w,fg);return y-59},437)
 pages.push(s)
 chapters.forEach(([heading,...paras],i)=>{
  s='';rect(0,0,400,560,'fffdf8');label(34,511,2,10,kind.toUpperCase()+'    /    '+title.toUpperCase(),'69578f')
  label(34,444,3,28,heading,'24222a')
  let y=393
  for(let p of paras){let line='';for(let w of p.split(' ')){if((line+w).length>46){label(34,y,1,14,line,'322f36');y-=21;line=''}line+=w+' '}label(34,y,1,14,line,'322f36');y-=40}
  label(34,32,2,10,'FOLIO     /     READING SERIES                                      '+(i+2),'786a88');pages.push(s)
 })
 const objs=['<< /Type /Catalog /Pages 2 0 R >>','<< /Type /Pages /Count '+pages.length+' /Kids ['+pages.map((_,i)=>(6+2*i)+' 0 R').join(' ')+'] >>',...['Times-Roman','Helvetica-Bold','Times-Bold'].map(f=>'<< /Type /Font /Subtype /Type1 /BaseFont /'+f+' >>')]
 pages.forEach((data,i)=>objs.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 400 560] /Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> /Contents '+(7+i*2)+' 0 R >>','<< /Length '+data.length+' >>\nstream\n'+data+'endstream'))
 let doc='%PDF-1.4\n',xref='xref\n0 '+(objs.length+1)+'\n0000000000 65535 f \n'
 objs.forEach((o,i)=>{xref+=String(doc.length).padStart(10,'0')+' 00000 n \n';doc+=(i+1)+' 0 obj\n'+o+'\nendobj\n'})
 return Buffer.from(doc+xref+'trailer\n<< /Size '+(objs.length+1)+' /Root 1 0 R >>\nstartxref\n'+doc.length+'\n%%EOF\n').toString('base64')
}
