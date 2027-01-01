const form = document.querySelector('#form');
form.addEventListener('submit', async e => {
 e.preventDefault(); const input = document.querySelector('#message'); const button = form.querySelector('button'); button.disabled = true;
 try { const response = await fetch('/chat', {method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify({message:input.value})}); const data = await response.json();
 const entry = document.createElement('p'); entry.textContent = 'Customer: '+input.value+' | Agent: '+(data.policy || data.error); document.querySelector('#conversation').append(entry); document.querySelector('#decision').textContent = JSON.stringify(data,null,2); if(response.ok) input.value='';
 } catch { document.querySelector('#decision').textContent='Local service unavailable.'; } finally {button.disabled=false;}
});