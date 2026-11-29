"""Nine authored browser defects/candidates; captured evidence, not model recipes."""
BASE='''<!doctype html><meta charset="utf-8"><title>Synthetic maintenance fixture</title>{body}<script>{script}</script>'''

def document(body,script=''):return BASE.format(body=body,script=script)

CASES=[
 ('WEB-001','encoding',document('<form><input name="name"><button>Send</button></form><output></output>',"document.querySelector('form').onsubmit=e=>{e.preventDefault();document.querySelector('output').textContent=btoa(document.querySelector('input').value)}"),
  document('<form><input name="name"><button>Send</button></form><output></output>',"document.querySelector('form').onsubmit=e=>{e.preventDefault();document.querySelector('output').textContent=document.querySelector('input').value}")),
 ('WEB-002','retry',document('<button>Submit booking</button><output></output>',"document.querySelector('button').onclick=async e=>{e.target.disabled=true;await fetch('/submit');}"),
  document('<button>Submit booking</button><output></output>',"document.querySelector('button').onclick=async e=>{e.target.disabled=true;try{const r=await fetch('/submit');document.querySelector('output').textContent=r.ok?'saved':'retry';}finally{e.target.disabled=false;}}")),
 ('WEB-003','keyboard',document('<div id="navigation" onclick="document.querySelector(\'output\').textContent=\'opened\'">Menu</div><output></output>'),
  document('<button id="navigation" onclick="document.querySelector(\'output\').textContent=\'opened\'">Menu</button><output></output>')),
 ('WEB-004','dialog',document('<style>#confirmation{position:fixed;z-index:1;inset:50px}#overlay{position:fixed;z-index:2;inset:0;background:gray}</style><div id="overlay"></div><div id="confirmation"><button onclick="document.querySelector(\'output\').textContent=\'confirmed\'">Confirm booking</button></div><output></output>'),
  document('<style>#confirmation{position:fixed;z-index:3;inset:50px}#overlay{position:fixed;z-index:2;inset:0;background:gray}</style><div id="overlay"></div><div id="confirmation"><button onclick="document.querySelector(\'output\').textContent=\'confirmed\'">Confirm booking</button></div><output></output>')),
 ('WEB-005','mobile-grid',document('<style>.grid{display:grid;grid-template-columns:repeat(3,300px)}</style><div class="grid"><div>A</div><div>B</div><div>C</div></div>'),
  document('<style>*{box-sizing:border-box}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))}@media(max-width:600px){.grid{grid-template-columns:minmax(0,1fr)}}</style><div class="grid"><div>A</div><div>B</div><div>C</div></div>')),
 ('WEB-006','http-error',document('<button>Place synthetic order</button><output></output>',"document.querySelector('button').onclick=async()=>{await fetch('/submit');document.querySelector('output').textContent='saved'}"),
  document('<button>Place synthetic order</button><output></output>',"document.querySelector('button').onclick=async()=>{try{const r=await fetch('/submit');document.querySelector('output').textContent=r.ok?'saved':'failed';}catch(e){document.querySelector('output').textContent='failed'}}")),
 ('WEB-007','insertion',document('<input><button>Preview</button><output></output>',"document.querySelector('button').onclick=()=>{document.querySelector('output').innerHTML=document.querySelector('input').value}"),
  document('<input><button>Preview</button><output></output>',"document.querySelector('button').onclick=()=>{document.querySelector('output').textContent=document.querySelector('input').value}")),
 ('WEB-008','duplicate-render',document('<button>Refresh</button><ul></ul>',"document.querySelector('button').onclick=()=>{for(const s of ['A','B']){const li=document.createElement('li');li.textContent=s;document.querySelector('ul').append(li)}}"),
  document('<button>Refresh</button><ul></ul>',"document.querySelector('button').onclick=()=>{const list=document.querySelector('ul');list.replaceChildren();for(const s of ['A','B']){const li=document.createElement('li');li.textContent=s;list.append(li)}}")),
 ('WEB-009','subdirectory-asset',document('<img id="asset" src="/asset.svg">'),
  document('<img id="asset" src="asset.svg">')),
]
