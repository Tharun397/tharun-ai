let activeChat=null;
const $=id=>document.getElementById(id);
const welcome=$('welcome'), messages=$('messages'), promptBox=$('prompt');
function toast(s){$('toast').textContent=s;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),2600)}
function showMessages(){welcome.classList.add('hidden');messages.classList.add('active')}
function addMessage(role,text){showMessages();const el=document.createElement('div');el.className='message '+role;const av=document.createElement('div');av.className='avatar-mini';av.textContent=role==='user'?'You':'✦';const body=document.createElement('div');body.className='message-content';body.textContent=text;el.append(av,body);messages.append(el);messages.scrollTop=messages.scrollHeight}
async function newChat(){activeChat=null;messages.innerHTML='';messages.classList.remove('active');welcome.classList.remove('hidden');promptBox.focus()}
$('newChat').onclick=newChat;
$('collapse').onclick=()=>$('sidebar')?.classList.toggle('collapsed');
$('plusBtn').onclick=()=>$('attachMenu').classList.toggle('hidden');
$('cameraPick').onclick=()=>$('cameraInput').click();
$('photoPick').onclick=()=>$('photoInput').click();
$('filePick').onclick=()=>$('fileInput').click();
['cameraInput','photoInput','fileInput'].forEach(id=>$(id).onchange=e=>{const names=[...e.target.files].map(f=>f.name);if(names.length)addMessage('user','📎 Selected: '+names.join(', ')+'\n(File is selected in this demo. Upload-to-AI processing needs to be connected next.)');$('attachMenu').classList.add('hidden');e.target.value=''});
$('imagesBtn').onclick=()=>toast('Image creation module is a planned next step.');
$('libraryBtn').onclick=()=>toast('Your conversations are saved in chat history. File library is a planned next step.');
function updateStats(n,limit){$('tokenCount').textContent=Number(n).toLocaleString();$('tokenRemaining').textContent=Math.max(0,limit-n).toLocaleString();$('tokenProgress').style.width=Math.min(100,n/limit*100)+'%'}
async function send(){const text=promptBox.value.trim();if(!text)return;promptBox.value='';promptBox.style.height='auto';addMessage('user',text);const loading=document.createElement('div');loading.className='message';loading.id='loading';loading.innerHTML='<div class="avatar-mini">✦</div><div class="message-content">Thinking…</div>';messages.append(loading);messages.scrollTop=messages.scrollHeight;
try{const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,chat_id:activeChat})});const d=await r.json();$('loading')?.remove();if(!r.ok)throw Error(d.error||'Request failed');activeChat=d.chat_id;addMessage('assistant',d.answer);updateStats(d.tokens_used,d.token_limit);await refreshHistory()}catch(e){$('loading')?.remove();addMessage('assistant','Sorry — '+e.message)}}
$('sendBtn').onclick=send;
promptBox.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();send()}});
promptBox.addEventListener('input',()=>{promptBox.style.height='auto';promptBox.style.height=Math.min(promptBox.scrollHeight,160)+'px'});
async function refreshHistory(){const r=await fetch('/api/chats');if(!r.ok)return;const rows=await r.json();$('history').innerHTML='';rows.forEach(c=>{const b=document.createElement('button');b.className='history-item';b.textContent='◷ '+c.title;b.onclick=()=>loadChat(c.id);$('history').append(b)})}
async function loadChat(id){const r=await fetch('/api/history/'+id);if(!r.ok)return;activeChat=id;const rows=await r.json();messages.innerHTML='';rows.forEach(m=>addMessage(m.role,m.content));showMessages()}
$('history').querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>loadChat(Number(b.dataset.id)));
function settings(open){$('settingsPanel').classList.toggle('hidden',!open)}
$('settingsBtn').onclick=()=>settings(true);$('topSettings').onclick=()=>settings(true);$('closeSettings').onclick=()=>settings(false);
document.addEventListener('click',e=>{if(!e.target.closest('#plusBtn,#attachMenu'))$('attachMenu').classList.add('hidden')});
$('voiceBtn').onclick=()=>{const SR=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SR){toast('Voice input is not supported in this browser. Try Chrome.');return}const rec=new SR();rec.lang='en-IN';rec.onresult=e=>{promptBox.value+=(promptBox.value?' ':'')+e.results[0][0].transcript;promptBox.focus()};rec.onerror=()=>toast('Could not capture voice. Check microphone permission.');rec.start();toast('Listening… allow microphone access')};
document.querySelectorAll('.suggestions button').forEach(b=>b.onclick=()=>{promptBox.value=b.textContent.replace(/^[^A-Za-z]+/,'');promptBox.focus()});
fetch('/api/profile').then(r=>r.json()).then(d=>updateStats(d.tokens_used,d.token_limit));
